"""Ceny w skrzyni (stash): rozpoznaje zakładkę, czyta ilości i podaje, co leży w którym polu.

Zakładki specjalne mają stałe pola: Perfect Chaos Orb zawsze wpada w to samo miejsce. Dlatego
program zna każde pole z góry, także te, które dziś są puste. Czyta tylko ilość z rogu ikony.
Wszystkie położenia są w pikselach obrazu gry o wysokości 1440 i przeliczane na inne rozdzielczości.
"""
import base64
import json
import os
import re
import threading
import urllib.request

import numpy as np

FOLDER = 48                # a tab inside a folder has a second row of tabs above it: everything lies this much lower
W, H = 885, 1015 + FOLDER  # the stash panel at game height 1440 (it always sits at the left edge)
TITLES = {"currency": "Currency", "delirium": "Delirium", "essence": "Esencje", "fragments": "Fragmenty", "runes": "Runy 1", "cores": "Runy 2", "expedition": "Expedition", "breach": "Katalizatory", "abyss": "Abyss", "souls": "Soul Cores", "idols": "Idole", "idols6": "Idole", "eyes": "Augmenty", "ritual": "Ritual"}
# the second row of idols has six places, or seven once the game shows one more: the same tab in two layouts
TWINS = {"idols": "idols6", "idols6": "idols"}
TWINS_ONE = {"idols6": "idols"}
# tab: [item name, x, y, width, height]; "*" = free slot, any item can lie there (recognised by its icon)
LAYOUTS = {
    "currency": [
        ["Orb of Transmutation", 45, 199, 79, 79], ["Greater Orb of Transmutation", 126, 199, 79, 79], ["Perfect Orb of Transmutation", 207, 199, 79, 79],
        ["Orb of Alchemy", 315, 199, 79, 79], ["Vaal Orb", 405, 199, 79, 79], ["Orb of Annulment", 495, 199, 79, 79],
        ["Lesser Jeweller's Orb", 603, 199, 79, 79], ["Greater Jeweller's Orb", 684, 199, 79, 79], ["Perfect Jeweller's Orb", 765, 199, 79, 79],
        ["Orb of Augmentation", 45, 289, 79, 79], ["Greater Orb of Augmentation", 126, 289, 79, 79], ["Perfect Orb of Augmentation", 207, 289, 79, 79],
        ["Orb of Chance", 315, 289, 79, 79], ["Fracturing Orb", 405, 289, 79, 79], ["Divine Orb", 495, 289, 79, 79],
        ["Artificer's Orb", 765, 289, 79, 79], ["Regal Orb", 45, 379, 79, 79], ["Greater Regal Orb", 126, 379, 79, 79],
        ["Perfect Regal Orb", 207, 379, 79, 79], ["Mirror of Kalandra", 360, 379, 79, 79], ["Hinekora's Lock", 450, 379, 79, 79],
        ["Arcanist's Etcher", 585, 406, 79, 79], ["Armourer's Scrap", 675, 406, 79, 79], ["Blacksmith's Whetstone", 765, 406, 79, 79],
        ["Exalted Orb", 45, 469, 79, 79], ["Greater Exalted Orb", 126, 469, 79, 79], ["Perfect Exalted Orb", 207, 469, 79, 79],
        ["Glassblower's Bauble", 675, 496, 79, 79], ["Gemcutter's Prism", 765, 496, 79, 79], ["Chaos Orb", 45, 559, 79, 79],
        ["Greater Chaos Orb", 126, 559, 79, 79], ["Perfect Chaos Orb", 207, 559, 79, 79], ["Scroll of Wisdom", 765, 613, 79, 79],
        ["Transmutation Shard", 270, 730, 79, 79], ["Regal Shard", 360, 730, 79, 79], ["Chance Shard", 450, 730, 79, 79],
        ["Artificer's Shard", 540, 730, 79, 79], ["*", 162, 829, 79, 79], ["*", 243, 829, 79, 79],
        ["*", 324, 829, 79, 79], ["*", 405, 829, 79, 79], ["*", 486, 829, 79, 79],
        ["*", 567, 829, 79, 79], ["*", 648, 829, 79, 79], ["*", 162, 910, 79, 79],
        ["*", 243, 910, 79, 79], ["*", 324, 910, 79, 79], ["*", 405, 910, 79, 79],
        ["*", 486, 910, 79, 79], ["*", 567, 910, 79, 79], ["*", 648, 910, 79, 79],
    ],
    "delirium": [
        ["Simulacrum Splinter", 353, 240, 79, 79], ["Simulacrum", 461, 240, 79, 79], ["Raven's Reflection", 406, 330, 79, 79],
        ["Diluted Liquid Ire", 109, 429, 79, 79], ["Diluted Liquid Guilt", 199, 429, 79, 79], ["Diluted Liquid Greed", 289, 429, 79, 79],
        ["Liquid Disgust", 523, 429, 79, 79], ["Liquid Despair", 613, 429, 79, 79], ["Concentrated Liquid Fear", 703, 429, 79, 79],
        ["Liquid Paranoia", 154, 519, 79, 79], ["Liquid Envy", 244, 519, 79, 79], ["Concentrated Liquid Suffering", 568, 519, 79, 79],
        ["Concentrated Liquid Isolation", 658, 519, 79, 79], ["Ancient Diluted Liquid Ire", 109, 631, 79, 79], ["Ancient Diluted Liquid Guilt", 199, 631, 79, 79],
        ["Ancient Diluted Liquid Greed", 289, 631, 79, 79], ["Ancient Liquid Disgust", 523, 631, 79, 79], ["Ancient Liquid Despair", 613, 631, 79, 79],
        ["Ancient Concentrated Liquid Fear", 703, 631, 79, 79], ["Ancient Liquid Paranoia", 154, 721, 79, 79], ["Ancient Liquid Envy", 244, 721, 79, 79],
        ["Ancient Concentrated Liquid Suffering", 568, 721, 79, 79], ["Ancient Concentrated Liquid Isolation", 658, 721, 79, 79], ["Potent Liquid Melancholy", 127, 838, 79, 79],
        ["Potent Liquid Ferocity", 219, 838, 79, 79], ["Potent Liquid Contempt", 312, 838, 79, 79], ["Ancient Potent Liquid Melancholy", 495, 838, 79, 79],
        ["Ancient Potent Liquid Ferocity", 587, 838, 79, 79], ["Ancient Potent Liquid Contempt", 680, 838, 79, 79],
    ],
    "essence": [
        ["Lesser Essence of the Body", 59, 192, 74, 74], ["Essence of the Body", 131, 192, 74, 74], ["Greater Essence of the Body", 203, 192, 74, 74],
        ["Perfect Essence of the Body", 280, 192, 74, 74], ["Lesser Essence of Command", 540, 192, 74, 74], ["Essence of Command", 612, 192, 74, 74],
        ["Greater Essence of Command", 684, 192, 74, 74], ["Perfect Essence of Command", 760, 192, 74, 74], ["Lesser Essence of the Mind", 59, 273, 74, 74],
        ["Essence of the Mind", 131, 273, 74, 74], ["Greater Essence of the Mind", 203, 273, 74, 74], ["Perfect Essence of the Mind", 280, 273, 74, 74],
        ["Lesser Essence of Abrasion", 540, 273, 74, 74], ["Essence of Abrasion", 612, 273, 74, 74], ["Greater Essence of Abrasion", 684, 273, 74, 74],
        ["Perfect Essence of Abrasion", 760, 273, 74, 74], ["Lesser Essence of Enhancement", 59, 354, 74, 74], ["Essence of Enhancement", 131, 354, 74, 74],
        ["Greater Essence of Enhancement", 203, 354, 74, 74], ["Perfect Essence of Enhancement", 280, 354, 74, 74], ["Lesser Essence of Sorcery", 540, 354, 74, 74],
        ["Essence of Sorcery", 612, 354, 74, 74], ["Greater Essence of Sorcery", 684, 354, 74, 74], ["Perfect Essence of Sorcery", 760, 354, 74, 74],
        ["Lesser Essence of Flames", 59, 435, 74, 74], ["Essence of Flames", 131, 435, 74, 74], ["Greater Essence of Flames", 203, 435, 74, 74],
        ["Perfect Essence of Flames", 280, 435, 74, 74], ["Lesser Essence of Haste", 540, 435, 74, 74], ["Essence of Haste", 612, 435, 74, 74],
        ["Greater Essence of Haste", 684, 435, 74, 74], ["Perfect Essence of Haste", 760, 435, 74, 74], ["Lesser Essence of Insulation", 59, 516, 74, 74],
        ["Essence of Insulation", 131, 516, 74, 74], ["Greater Essence of Insulation", 203, 516, 74, 74], ["Perfect Essence of Insulation", 280, 516, 74, 74],
        ["Lesser Essence of Alacrity", 540, 516, 74, 74], ["Essence of Alacrity", 612, 516, 74, 74], ["Greater Essence of Alacrity", 684, 516, 74, 74],
        ["Perfect Essence of Alacrity", 760, 516, 74, 74], ["Lesser Essence of Ice", 59, 597, 74, 74], ["Essence of Ice", 131, 597, 74, 74],
        ["Greater Essence of Ice", 203, 597, 74, 74], ["Perfect Essence of Ice", 280, 597, 74, 74], ["Lesser Essence of Seeking", 540, 597, 74, 74],
        ["Essence of Seeking", 612, 597, 74, 74], ["Greater Essence of Seeking", 684, 597, 74, 74], ["Perfect Essence of Seeking", 760, 597, 74, 74],
        ["Lesser Essence of Thawing", 59, 678, 74, 74], ["Essence of Thawing", 131, 678, 74, 74], ["Greater Essence of Thawing", 203, 678, 74, 74],
        ["Perfect Essence of Thawing", 280, 678, 74, 74], ["Lesser Essence of Battle", 540, 678, 74, 74], ["Essence of Battle", 612, 678, 74, 74],
        ["Greater Essence of Battle", 684, 678, 74, 74], ["Perfect Essence of Battle", 760, 678, 74, 74], ["Lesser Essence of Electricity", 59, 759, 74, 74],
        ["Essence of Electricity", 131, 759, 74, 74], ["Greater Essence of Electricity", 203, 759, 74, 74], ["Perfect Essence of Electricity", 280, 759, 74, 74],
        ["Essence of Hysteria", 374, 759, 74, 74], ["Essence of Horror", 446, 759, 74, 74], ["Lesser Essence of the Infinite", 540, 759, 74, 74],
        ["Essence of the Infinite", 612, 759, 74, 74], ["Greater Essence of the Infinite", 684, 759, 74, 74], ["Perfect Essence of the Infinite", 760, 759, 74, 74],
        ["Lesser Essence of Grounding", 59, 840, 74, 74], ["Essence of Grounding", 131, 840, 74, 74], ["Greater Essence of Grounding", 203, 840, 74, 74],
        ["Perfect Essence of Grounding", 280, 840, 74, 74], ["Essence of Delirium", 374, 840, 74, 74], ["Essence of Insanity", 446, 840, 74, 74],
        ["Lesser Essence of Opulence", 540, 840, 74, 74], ["Essence of Opulence", 612, 840, 74, 74], ["Greater Essence of Opulence", 684, 840, 74, 74],
        ["Perfect Essence of Opulence", 760, 840, 74, 74], ["Lesser Essence of Ruin", 59, 921, 74, 74], ["Essence of Ruin", 131, 921, 74, 74],
        ["Greater Essence of Ruin", 203, 921, 74, 74], ["Perfect Essence of Ruin", 280, 921, 74, 74], ["Essence of the Abyss", 374, 921, 74, 74],
        ["Essence of the Breach", 446, 921, 74, 74],
    ],
    "fragments": [
        ["Ancient Crisis Fragment", 324, 308, 79, 79], ["Weathered Crisis Fragment", 405, 308, 79, 79], ["Faded Crisis Fragment", 486, 308, 79, 79],
        ["Breach Splinter", 109, 425, 79, 79], ["Breachstone", 199, 425, 79, 79], ["Origin Spark", 405, 425, 79, 79],
        ["An Audience with the King", 73, 720, 79, 79], ["Call of the Shadows", 323, 720, 79, 79], ["Simulacrum Splinter", 440, 720, 79, 79],
        ["Simulacrum", 530, 720, 79, 79], ["Raven's Reflection", 620, 720, 79, 79], ["Kulemak's Invitation", 737, 720, 79, 79],
        ["Deadly Fate", 324, 855, 79, 79], ["Cowardly Fate", 405, 855, 79, 79], ["Victorious Fate", 486, 855, 79, 79],
        ["Shattered Triskelion", 621, 352, 148, 148], ["Breachlord Sac", 120, 516, 148, 148], ["Origin Cradle", 371, 516, 148, 148],
        ["The Triskelion Reforged", 621, 516, 148, 148], ["Head of the King", 163, 721, 150, 78],
    ],
    "runes": [
        ["Lesser Desert Rune", 45, 263, 79, 79], ["Desert Rune", 126, 263, 79, 79], ["Greater Desert Rune", 207, 263, 79, 79],
        ["Lesser Glacial Rune", 324, 263, 79, 79], ["Glacial Rune", 405, 263, 79, 79], ["Greater Glacial Rune", 486, 263, 79, 79],
        ["Lesser Storm Rune", 603, 263, 79, 79], ["Storm Rune", 684, 263, 79, 79], ["Greater Storm Rune", 765, 263, 79, 79],
        ["Lesser Iron Rune", 45, 353, 79, 79], ["Iron Rune", 126, 353, 79, 79], ["Greater Iron Rune", 207, 353, 79, 79],
        ["Lesser Body Rune", 324, 353, 79, 79], ["Body Rune", 405, 353, 79, 79], ["Greater Body Rune", 486, 353, 79, 79],
        ["Lesser Mind Rune", 603, 353, 79, 79], ["Mind Rune", 684, 353, 79, 79], ["Greater Mind Rune", 765, 353, 79, 79],
        ["Lesser Rebirth Rune", 45, 443, 79, 79], ["Rebirth Rune", 126, 443, 79, 79], ["Greater Rebirth Rune", 207, 443, 79, 79],
        ["Lesser Inspiration Rune", 324, 443, 79, 79], ["Inspiration Rune", 405, 443, 79, 79], ["Greater Inspiration Rune", 486, 443, 79, 79],
        ["Lesser Stone Rune", 603, 443, 79, 79], ["Stone Rune", 684, 443, 79, 79], ["Greater Stone Rune", 765, 443, 79, 79],
        ["Lesser Robust Rune", 45, 533, 79, 79], ["Robust Rune", 126, 533, 79, 79], ["Greater Robust Rune", 207, 533, 79, 79],
        ["Lesser Adept Rune", 324, 533, 79, 79], ["Adept Rune", 405, 533, 79, 79], ["Greater Adept Rune", 486, 533, 79, 79],
        ["Lesser Resolve Rune", 603, 533, 79, 79], ["Resolve Rune", 684, 533, 79, 79], ["Greater Resolve Rune", 765, 533, 79, 79],
        ["Lesser Ward Rune", 184, 623, 79, 79], ["Ward Rune", 265, 623, 79, 79], ["Greater Ward Rune", 346, 623, 79, 79],
        ["Lesser Charging Rune", 463, 623, 79, 79], ["Charging Rune", 544, 623, 79, 79], ["Greater Charging Rune", 625, 623, 79, 79],
        ["Greater Rune of Leadership", 45, 731, 79, 79], ["Greater Rune of Tithing", 135, 731, 79, 79], ["Greater Rune of Alacrity", 225, 731, 79, 79],
        ["Greater Rune of Nobility", 315, 731, 79, 79], ["Farrul's Rune of the Hunt", 585, 731, 79, 79], ["Thane Myrk's Rune of Summer", 675, 731, 79, 79],
        ["Lady Hestra's Rune of Winter", 765, 731, 79, 79], ["Thane Leld's Rune of Spring", 45, 821, 79, 79], ["Fenumus' Rune of Agony", 135, 821, 79, 79],
        ["Thane Girt's Rune of Wildness", 225, 821, 79, 79], ["Hedgewitch Assandra's Rune of Wisdom", 315, 821, 79, 79], ["Saqawal's Rune of the Sky", 405, 821, 79, 79],
        ["The Greatwolf's Rune of Willpower", 495, 821, 79, 79], ["Craiceann's Rune of Recovery", 585, 821, 79, 79], ["Craiceann's Rune of Warding", 675, 821, 79, 79],
        ["Countess Seske's Rune of Archery", 765, 821, 79, 79], ["Saqawal's Rune of Erosion", 45, 911, 79, 79], ["Saqawal's Rune of Memory", 135, 911, 79, 79],
        ["The Greatwolf's Rune of Claws", 225, 911, 79, 79], ["Courtesan Mannan's Rune of Cruelty", 315, 911, 79, 79], ["Thane Grannell's Rune of Mastery", 405, 911, 79, 79],
        ["Fenumus' Rune of Spinning", 495, 911, 79, 79], ["Fenumus' Rune of Draining", 585, 911, 79, 79], ["Farrul's Rune of Grace", 675, 911, 79, 79],
        ["Farrul's Rune of the Chase", 765, 911, 79, 79],
    ],
    "cores": [
        ["Warding Rune of Reinforcement", 45, 263, 79, 79], ["Warding Rune of Protection", 135, 263, 79, 79], ["Warding Rune of Disintegration", 225, 263, 79, 79],
        ["Warding Rune of Symbiosis", 315, 263, 79, 79], ["Warding Rune of Stability", 405, 263, 79, 79], ["Warding Rune of Glancing", 495, 263, 79, 79],
        ["Warding Rune of Armature", 585, 263, 79, 79], ["Warding Rune of Obsession", 675, 263, 79, 79], ["Warding Rune of Equinox", 765, 263, 79, 79],
        ["Warding Rune of Desperation", 45, 353, 79, 79], ["Warding Rune of Courage", 135, 353, 79, 79], ["Warding Rune of Nourishment", 225, 353, 79, 79],
        ["Warding Rune of Heart", 315, 353, 79, 79], ["Warding Rune of Annihilation", 405, 353, 79, 79], ["Warding Rune of Salvaging", 495, 353, 79, 79],
        ["Warding Rune of Bodyguards", 630, 353, 79, 79], ["Warding Rune of Hollowing", 720, 353, 79, 79], ["Ancient Rune of Extraction", 45, 452, 79, 79],
        ["Ancient Rune of Blades", 135, 452, 79, 79], ["Ancient Rune of Mechanism", 225, 452, 79, 79], ["Ancient Rune of Shattering", 315, 452, 79, 79],
        ["Ancient Rune of Prowess", 405, 452, 79, 79], ["Ancient Rune of Control", 495, 452, 79, 79], ["Ancient Rune of Discovery", 585, 452, 79, 79],
        ["Ancient Rune of Decay", 675, 452, 79, 79], ["Ancient Rune of Witchcraft", 765, 452, 79, 79], ["Ancient Rune of the Horde", 45, 542, 79, 79],
        ["Ancient Rune of Animosity", 135, 542, 79, 79], ["Ancient Rune of Detonation", 225, 542, 79, 79], ["Ancient Rune of Retaliation", 315, 542, 79, 79],
        ["Ancient Rune of Splinters", 405, 542, 79, 79], ["Ancient Rune of Dueling", 495, 542, 79, 79], ["Ancient Rune of the Titan", 585, 542, 79, 79],
        ["Rune of Vitality", 45, 632, 79, 79], ["Rune of the Hunt", 135, 632, 79, 79], ["Rune of Liberation", 225, 632, 79, 79],
        ["Rune of Culmination", 315, 632, 79, 79], ["Rune of Renown", 405, 632, 79, 79], ["Rune of Accumulation", 495, 632, 79, 79],
        ["Rune of Foundations", 585, 632, 79, 79], ["Rune of the Prism", 675, 632, 79, 79], ["Rune of the Blossom", 765, 632, 79, 79],
        ["Rune of Consistency", 45, 722, 79, 79], ["Rune of Reach", 135, 722, 79, 79], ["Rune of Vital Flame", 225, 722, 79, 79],
        ["Rune of Confrontation", 315, 722, 79, 79], ["Passion of Aldur", 135, 821, 79, 79], ["Breath of Aldur", 225, 821, 79, 79],
        ["Ire of Aldur", 315, 821, 79, 79], ["Betrayal of Aldur", 405, 821, 79, 79], ["Serle's Triumph", 495, 821, 79, 79],
        ["Cadigan's Epiphany", 585, 821, 79, 79], ["Astrid's Creativity", 675, 821, 79, 79], ["Uhtred's Sidereus", 45, 911, 79, 79],
        ["Kolr's Hunt", 135, 911, 79, 79], ["Vorana's Carnage", 225, 911, 79, 79], ["Thrud's Might", 315, 911, 79, 79],
        ["Medved's Tending", 405, 911, 79, 79], ["Katla's Gloom", 495, 911, 79, 79], ["Masterwork Rune", 585, 911, 79, 79],
        ["Aldur's Legacy", 765, 911, 79, 79],
    ],
    "expedition": [
        ["Expedition Logbook", 225, 233, 79, 79], ["Medved's Saga", 315, 233, 79, 79], ["Vorana's Saga", 405, 233, 79, 79],
        ["Uhtred's Saga", 495, 233, 79, 79], ["Olroth's Saga", 585, 233, 79, 79], ["Verisium", 270, 530, 79, 79],
        ["Exceptional Verisium", 360, 530, 79, 79], ["Liquid Verisium", 540, 530, 79, 79], ["Medved's Crest of the Circle", 270, 620, 79, 79],
        ["Vorana's Crest of the Scythe", 360, 620, 79, 79], ["Uhtred's Crest of the Chalice", 450, 620, 79, 79], ["Olroth's Crest of the Sun", 540, 620, 79, 79],
        ["Runic Alloy", 135, 719, 79, 79], ["Adaptive Alloy", 225, 719, 79, 79], ["Protective Alloy", 315, 719, 79, 79],
        ["Expansive Alloy", 405, 719, 79, 79], ["Swift Alloy", 495, 719, 79, 79], ["Cyclonic Alloy", 585, 719, 79, 79],
        ["Prismatic Alloy", 675, 719, 79, 79], ["Mystic Alloy", 180, 809, 79, 79], ["Sovereign Alloy", 270, 809, 79, 79],
        ["Celestial Alloy", 360, 809, 79, 79], ["Transcendent Alloy", 450, 809, 79, 79], ["The Runebinder's Alloy", 540, 809, 79, 79],
        ["The Runefather's Alloy", 630, 809, 79, 79], ["Blazing Flux", 270, 908, 79, 79], ["Chilling Flux", 360, 908, 79, 79],
        ["Crackling Flux", 450, 908, 79, 79], ["Void Flux", 540, 908, 79, 79], ["Shattered Triskelion", 290, 362, 150, 150],
        ["The Triskelion Reforged", 451, 362, 150, 150],
    ],
    "breach": [
        ["Breach Splinter", 360, 300, 79, 79], ["Breachstone", 450, 300, 79, 79], ["Flesh Catalyst", 180, 577, 79, 79],
        ["Neural Catalyst", 270, 577, 79, 79], ["Adaptive Catalyst", 360, 577, 79, 79], ["Uul-Netol's Catalyst", 450, 577, 79, 79],
        ["Xoph's Catalyst", 540, 577, 79, 79], ["Tul's Catalyst", 630, 577, 79, 79], ["Esh's Catalyst", 135, 667, 79, 79],
        ["Chayula's Catalyst", 225, 667, 79, 79], ["Carapace Catalyst", 315, 667, 79, 79], ["Reaver Catalyst", 405, 667, 79, 79],
        ["Sibilant Catalyst", 495, 667, 79, 79], ["Skittering Catalyst", 585, 667, 79, 79], ["Necrotic Catalyst", 675, 667, 79, 79],
        ["Refined Flesh Catalyst", 180, 784, 79, 79], ["Refined Neural Catalyst", 270, 784, 79, 79], ["Refined Adaptive Catalyst", 360, 784, 79, 79],
        ["Refined Uul-Netol's Catalyst", 450, 784, 79, 79], ["Refined Xoph's Catalyst", 540, 784, 79, 79], ["Refined Tul's Catalyst", 630, 784, 79, 79],
        ["Refined Esh's Catalyst", 135, 874, 79, 79], ["Refined Chayula's Catalyst", 225, 874, 79, 79], ["Refined Carapace Catalyst", 315, 874, 79, 79],
        ["Refined Reaver Catalyst", 405, 874, 79, 79], ["Refined Sibilant Catalyst", 495, 874, 79, 79], ["Refined Skittering Catalyst", 585, 874, 79, 79],
        ["Refined Necrotic Catalyst", 675, 874, 79, 79], ["Breachlord Sac", 370, 391, 150, 150],
    ],
    "abyss": [
        ["Kulemak's Invitation", 404, 241, 79, 79], ["Preserved Cranium", 404, 374, 79, 79], ["Gnawed Jawbone", 316, 462, 79, 79],
        ["Preserved Jawbone", 404, 462, 79, 79], ["Ancient Jawbone", 491, 462, 79, 79], ["Gnawed Collarbone", 272, 550, 79, 79],
        ["Preserved Collarbone", 361, 550, 79, 79], ["Ancient Collarbone", 449, 550, 79, 79], ["Altered Collarbone", 537, 550, 79, 79],
        ["Gnawed Rib", 316, 638, 79, 79], ["Preserved Rib", 404, 638, 79, 79], ["Ancient Rib", 491, 638, 79, 79],
        ["Preserved Vertebrae", 404, 727, 79, 79], ["Omen of Abyssal Echoes", 96, 858, 79, 79], ["Omen of the Sovereign", 184, 858, 79, 79],
        ["Omen of the Liege", 272, 858, 79, 79], ["Omen of the Blackblooded", 361, 858, 79, 79], ["Omen of Putrefaction", 449, 858, 79, 79],
        ["Omen of Light", 537, 858, 79, 79], ["Omen of Sinistral Necromancy", 625, 858, 79, 79], ["Omen of Dextral Necromancy", 713, 858, 79, 79],
    ],
    "souls": [
        ["Soul Core of Topotante", 90, 277, 79, 79], ["Soul Core of Tacati", 180, 277, 79, 79], ["Soul Core of Opiloti", 270, 277, 79, 79],
        ["Soul Core of Jiquani", 360, 277, 79, 79], ["Soul Core of Zalatl", 450, 277, 79, 79], ["Soul Core of Citaqualotl", 540, 277, 79, 79],
        ["Soul Core of Puhuarte", 630, 277, 79, 79], ["Soul Core of Tzamoto", 720, 277, 79, 79], ["Soul Core of Xopec", 90, 367, 79, 79],
        ["Soul Core of Quipolatl", 180, 367, 79, 79], ["Soul Core of Ticaba", 270, 367, 79, 79], ["Soul Core of Atmohua", 360, 367, 79, 79],
        ["Soul Core of Cholotl", 450, 367, 79, 79], ["Soul Core of Zantipi", 540, 367, 79, 79], ["Soul Core of Azcapa", 630, 367, 79, 79],
        ["Soul Core of Vizoma", 720, 367, 79, 79], ["Atmohua's Soul Core of Retreat", 90, 484, 79, 79], ["Hayoxi's Soul Core of Heatproofing", 180, 484, 79, 79],
        ["Zalatl's Soul Core of Insulation", 270, 484, 79, 79], ["Topotante's Soul Core of Dampening", 360, 484, 79, 79], ["Cholotl's Soul Core of War", 450, 484, 79, 79],
        ["Quipolatl's Soul Core of Flow", 540, 484, 79, 79], ["Tzamoto's Soul Core of Ferocity", 630, 484, 79, 79], ["Uromoti's Soul Core of Attenuation", 720, 484, 79, 79],
        ["Opiloti's Soul Core of Assault", 135, 574, 79, 79], ["Guatelitzi's Soul Core of Endurance", 225, 574, 79, 79], ["Xopec's Soul Core of Power", 315, 574, 79, 79],
        ["Estazunti's Soul Core of Convalescence", 405, 574, 79, 79], ["Tacati's Soul Core of Affliction", 495, 574, 79, 79], ["Xipocado's Soul Core of Dominion", 585, 574, 79, 79],
        ["Citaqualotl's Soul Core of Foulness", 675, 574, 79, 79], ["Jiquani's Soul Core of Automation", 135, 691, 79, 79], ["Jiquani's Soul Core of Malediction", 225, 691, 79, 79],
        ["Jiquani's Soul Core of Targeting", 315, 691, 79, 79], ["Jiquani's Soul Core of Rallying", 405, 691, 79, 79], ["Jiquani's Soul Core of Radiance", 495, 691, 79, 79],
        ["Jiquani's Soul Core of Severing", 585, 691, 79, 79], ["Jiquani's Soul Core of Rippling", 675, 691, 79, 79], ["Jiquani's Soul Core of Quaking", 180, 781, 79, 79],
        ["Jiquani's Soul Core of Munitions", 270, 781, 79, 79], ["Jiquani's Soul Core of Snares", 360, 781, 79, 79], ["Jiquani's Soul Core of Abundance", 450, 781, 79, 79],
        ["Jiquani's Soul Core of Squalls", 540, 781, 79, 79], ["Jiquani's Soul Core of Thundering", 630, 781, 79, 79], ["Atziri's Soul Core of Devotion", 270, 898, 79, 79],
        ["Atziri's Soul Core of Vitality", 360, 898, 79, 79], ["Atziri's Soul Core of Alacrity", 450, 898, 79, 79], ["Atziri's Soul Core of Inoculation", 540, 898, 79, 79],
    ],
    "idols": [
        ["Snake Idol", 90, 295, 79, 79], ["Primate Idol", 180, 295, 79, 79], ["Owl Idol", 270, 295, 79, 79],
        ["Cat Idol", 360, 295, 79, 79], ["Wolf Idol", 450, 295, 79, 79], ["Boar Idol", 540, 295, 79, 79],
        ["Bear Idol", 630, 295, 79, 79], ["Ox Idol", 720, 295, 79, 79], ["Stag Idol", 135, 403, 79, 79],
        ["Rabbit Idol", 225, 403, 79, 79], ["Fox Idol", 315, 403, 79, 79], ["Panther Idol", 405, 403, 79, 79],
        ["Stoat Idol", 495, 403, 79, 79], ["Hawk Idol", 585, 403, 79, 79], ["*", 675, 403, 79, 79], ["Idol of Sirrius", 135, 556, 79, 79],
        ["Idol of Thruldana", 225, 556, 79, 79], ["Idol of Grold", 315, 556, 79, 79], ["Idol of Eeshta", 405, 556, 79, 79],
        ["Idol of Egrin", 495, 556, 79, 79], ["Idol of Maxarius", 585, 556, 79, 79], ["Idol of Ralakesh", 675, 556, 79, 79],
        ["Idol of Greust", 135, 709, 79, 79], ["Idol of Yeena", 225, 709, 79, 79], ["Idol of Eramir", 315, 709, 79, 79],
        ["Idol of Oak", 405, 709, 79, 79], ["Idol of Alira", 495, 709, 79, 79], ["Idol of Kraityn", 585, 709, 79, 79],
        ["Idol of Silk", 675, 709, 79, 79], ["Idol of the Sycophant", 315, 862, 79, 79], ["Idol of the Martyr", 405, 862, 79, 79],
        ["Idol of the Pharisee", 495, 862, 79, 79],
    ],
    "idols6": [
        ["Snake Idol", 90, 295, 79, 79], ["Primate Idol", 180, 295, 79, 79], ["Owl Idol", 270, 295, 79, 79],
        ["Cat Idol", 360, 295, 79, 79], ["Wolf Idol", 450, 295, 79, 79], ["Boar Idol", 540, 295, 79, 79],
        ["Bear Idol", 630, 295, 79, 79], ["Ox Idol", 720, 295, 79, 79], ["Stag Idol", 180, 403, 79, 79],
        ["Rabbit Idol", 270, 403, 79, 79], ["Fox Idol", 360, 403, 79, 79], ["Panther Idol", 450, 403, 79, 79],
        ["Stoat Idol", 540, 403, 79, 79], ["Hawk Idol", 630, 403, 79, 79], ["Idol of Sirrius", 135, 556, 79, 79],
        ["Idol of Thruldana", 225, 556, 79, 79], ["Idol of Grold", 315, 556, 79, 79], ["Idol of Eeshta", 405, 556, 79, 79],
        ["Idol of Egrin", 495, 556, 79, 79], ["Idol of Maxarius", 585, 556, 79, 79], ["Idol of Ralakesh", 675, 556, 79, 79],
        ["Idol of Greust", 135, 709, 79, 79], ["Idol of Yeena", 225, 709, 79, 79], ["Idol of Eramir", 315, 709, 79, 79],
        ["Idol of Oak", 405, 709, 79, 79], ["Idol of Alira", 495, 709, 79, 79], ["Idol of Kraityn", 585, 709, 79, 79],
        ["Idol of Silk", 675, 709, 79, 79], ["Idol of the Sycophant", 315, 862, 79, 79], ["Idol of the Martyr", 405, 862, 79, 79],
        ["Idol of the Pharisee", 495, 862, 79, 79],
    ],
    "eyes": [
        ["Amanamu's Gaze", 270, 281, 79, 79], ["Tecrod's Gaze", 360, 281, 79, 79], ["Kurgal's Gaze", 450, 281, 79, 79],
        ["Ulaman's Gaze", 540, 281, 79, 79], ["Guatelitzi's Thesis", 270, 434, 79, 79], ["Citaqualotl's Thesis", 360, 434, 79, 79],
        ["Jiquani's Thesis", 450, 434, 79, 79], ["Quipolatl's Thesis", 540, 434, 79, 79], ["Raven-Touched Shard", 405, 587, 79, 79],
        ["Emergent Vigour", 270, 740, 79, 79], ["Emergent Possibility", 360, 740, 79, 79], ["Emergent Protection", 450, 740, 79, 79],
        ["Emergent Instinct", 540, 740, 79, 79], ["Carved Cunning", 270, 893, 79, 79], ["Carved Majesty", 360, 893, 79, 79],
        ["Carved Mischief", 450, 893, 79, 79], ["Carved Tenacity", 540, 893, 79, 79],
    ],
    "ritual": [
        ["An Audience with the King", 271, 199, 79, 79], ["Call of the Shadows", 539, 199, 79, 79], ["Omen of Homogenising Coronation", 270, 334, 79, 79],
        ["Omen of Gambling", 464, 334, 79, 79], ["Omen of Bartering", 545, 334, 79, 79], ["Omen of Sinistral Exaltation", 144, 451, 79, 79],
        ["Omen of Dextral Exaltation", 225, 451, 79, 79], ["Omen of Greater Exaltation", 306, 451, 79, 79], ["Omen of Sinistral Erasure", 423, 451, 79, 79],
        ["Omen of Dextral Erasure", 504, 451, 79, 79], ["Omen of Whittling", 585, 451, 79, 79], ["Omen of Homogenising Exaltation", 184, 532, 79, 79],
        ["Omen of Catalysing Exaltation", 265, 532, 79, 79], ["Omen of Chaotic Rarity", 423, 532, 79, 79], ["Omen of Chaotic Quantity", 504, 532, 79, 79],
        ["Omen of Chaotic Monsters", 585, 532, 79, 79], ["Omen of Chaotic Effectiveness", 666, 532, 79, 79], ["Omen of Sinistral Annulment", 166, 649, 79, 79],
        ["Omen of Dextral Annulment", 247, 649, 79, 79], ["Omen of Chance", 364, 649, 79, 79], ["Omen of the Ancients", 445, 649, 79, 79],
        ["Omen of the Blessed", 562, 649, 79, 79], ["Omen of Sanctification", 643, 649, 79, 79], ["Omen of Dextral Crystallisation", 166, 766, 79, 79],
        ["Omen of Sinistral Crystallisation", 247, 766, 79, 79], ["Omen of Resurgence", 144, 901, 79, 79], ["Omen of Amelioration", 225, 901, 79, 79],
        ["Omen of Refreshment", 306, 901, 79, 79], ["Omen of the Hunt", 423, 901, 79, 79], ["Omen of Answered Prayers", 504, 901, 79, 79],
        ["Omen of Secret Compartments", 585, 901, 79, 79], ["Omen of Reinforcements", 666, 901, 79, 79], ["Head of the King", 370, 201, 150, 78],
    ],
}
FRAME = {81: "iVBORw0KGgoAAAANSUhEUgAAAFEAAABRCAAAAACP5BXqAAADWUlEQVRYw81ZWW/UQAy2Pc6xu/RcIShCoAoJhASIJx7giR/MP0ECXkGqgAooZVFLu2mu8ZhJtnShF5eRmIdEyjhf7PE39tjBq3UAJkfaxpvUeXBpW0HitPZIKYn4FMUjpqylpgSo0io5ZBQVzqT1HJ/lUjukRj0t4lqW++lC5eC6bE4JGgVMFeJgB2eMflpDd5lJBk0ut7sB63p1+YApGS8PX4yXtoblwuKIOhFUjRoTwnmQcVZCD4sUipDeepfufHw8nQJjWeGND8O7OQTXNpohYNK/NPv+aUM6nBA6Ge8DIAPkmF4Tv732fDphzwLhwZOdLADFFeKIODP3bMR+plcPgsRVok6JQEEfaVnVLGt+I3329g389SDYurm1HzWerI+ebmYL/ncB5PiDdO99WOctdqhLmS4U8ufKKfRObJc+u2WZsJsWTQAv9d8anZPTINgS5W5lCEbDMSwyZdM6WCFCs00sDbViAYY92auCqpIasVIREX3kJYOC4WB2BKaDMkAjiw/JSWZreAiJlKgaWw1BTa0+L67+sY4OrRHBGpHA2jMi5r4290yMZFb70B3paMQgpEM+qrXVGMw9Y66jkj0i/vd8BPM94+zZY7mMSISkVvGxszUe3JHUNnFZ5pnvMpc5w9F4H0bPgM3ZTOd5xtzq//dMMdfRPnMR+mDLcDS2m8DcM2rumQD22dV6HVNAa8+QcaigBsAH4z1jvLPjSUptq65YF3YRTSx1JPuTPYpYe8aYj9Zs7KKZpYqxf/QPTnvOlN8qXS40BAxejOOjL7HPhTZadii++VYnWaEmuXXtmgykJUyNMDsQlySXmFZym9KwCziNrE9I6wuJWWXUlM1HpuITRwZh5mLXmuafU5x7DL95bvZwHv/w6B56EZ2+rliT+7SJ7N3JNl1//f7FYzjHqvUk2pqOS4b8VewKHyydlDkq5vHnm78TdpuIB184dscnK/eanW0L31x6+LLJWOvxxb07G66eLSKe2ik4jSzhaJriP47Yapfk9iCMSrziBw0PV1f3yZ9Syzp3dlDopLmDdZDF5m38P7JBeyPlwOOy8G+r4sJOFVM3/oIX4AcWdJcYwKi9WDTZcn7AUMQ/FMNPVO8OfH0yFOH5xcYMMbio42DbZe1of+8rLGuGROSWYUsAAAAASUVORK5CYII=",
         74: "iVBORw0KGgoAAAANSUhEUgAAAEoAAABKCAAAAAA5u52tAAADMklEQVRYw81YW2sTURCemTNnd5NUeyO19kGoYkFQ8cmH+pv9J4L6JgoF77UG0ku22ds54+zGYotVbHcePBCyycl8mfOdueP9jZXh6+Hy/t35BEckACgiNTi4dOk+IIQoUR9czOPm9udk+m13NjtueF7gva/DRxlEV1eSIjC1EvFSpKBfS2i36waQATJM7oTm4Par2WTEECA+fT5NI1CoxQMQtUKXQ4lq1SkkMQASoIdIUZ7JvCgHPG72kpcf3sP1F8H+zv4JBp5sj158zMb1v4sGufg5PfgSt3l/i1GWUxlPrwAlvx6wfePNT24lTIRneRWhblm88sliK+OIvTKH9Zwztzo8f9FXW7gQcAw3iYezsrut5tq0J/qqDqjgnOoAfRdSkXuaU2UAhdggCYOAxWJKCGyWesniDrAvkoCBTme6UIxGBxQSADOy0AgJCdFMKzA7IQUxox2srKG1K+96Hswvwr6V27QmGuxoN0MSsjuhnbXrAQ1NFP4nE10kMSS24MqljtDsAm3d2TKKdqWcFZT8byYqWknaxXa0wiIHTTCJx0BglnLsuBLLIKNNhpldoRkUodERNchIE8zKD7S6wQDsbDyanEZlEytt28Ngx5WRMQhhBAPe0bV5UPraVSfu7CqZaBWQJTRWib4+PRf6+unWlIhnWkm/XOizznEsuPKDUEdKQgfWD9B5f0t4NTPIXlXYniCVS75nl6qi1bz6llL+vVDK0feCktlecUj+ye0EOR1dH2ol1bHFOu1w9u5GA0cbuHzxn1otXdv88N/51p/wG8TTI/7IMFl9XE3f9woLt3bfVukhl+vj44d7rlwY6wX2/9AdhLMt0jFFDBL8g0EczW/ixqDi4draCTU/S4jz84zLHU4WWxqjUg5Vg7hHxyM5wa3Nee6LjXxpWvzW0+Gf4xN2Lw0rVI/zKh1kp5FznTwOv1N5OGhKLUauBBWdajU4cGk9OjlexpVIXjTtAEvABANiVQZtyEI3Gem0dKhbmsW1ZaBOcewcRIeaxFJpkxp1UgQJs44HUFuKlkhiqMlleVFTF/N1SNoO9BxFaqE00ymU68ofUfiInoOTlCRyyuEHebJq7SjIdYsAAAAASUVORK5CYII="}      # the border of a slot
CHARS = "0123456789K"
GLYPH = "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"
GLYPH_W = "iVBORw0KGgoAAAANSUhEUgAAAKUAAAAXCAAAAABPQtB4AAAFbklEQVRIx4VXb2hbVRQ/+fPSbik1nSOdM1oyK9WOjTn3IYUZkYgwrShbXdmfDxtlWpgI24eiEBH7oR2T+mX9UmSVysS1qwyFFaHIRKUgdMVuQrRbLAkLvLaSzCVZm/eaxHvuve/de9OkXtJ777m/c8/53XP/nFcH6CDKDoA0725jDYrOEvaMHVQ0PAygYlZMNckEXbEESQCPAbx6Wii7tmJdwy8Y1nSpuKFI2y1Qq2hmidacnddEnlw0hVqO/NWXlJkNyBDdsqkmrFI3GvPoqeGv2rjbdlL0bLGWIikayIj8iZhh1xatyEIuT6oS8e9S5qIpj0E611gUnVCylmbUJlqFpZcEoIg/498mzlBwIqFzF+pgze0AGidGcdlvGjYPzdRM48/8i1WiQpW8lMvfeHI88iIIangbqJU8M+VAoYxNmf54ITJZnBOKxaJhrBbz97hnaSNNcNRBUVs3cwtURMhsMsFAt5CZOnHLzJmQacrQYLlcjIWxRFHDMHKMJAyT5bi0pXzetn3h9MueBsbXi/X6WNypOTWPR9M2BNkNubWlhHYU+xPdzAWu0LCDaTBT8CXb2YYm2i6dwPp50nn9neVdz8He8yivNnLlZsrywGBHh3CYebj7Mclz5s79Jukouu7diTxoZbYzhQ37svCFNlNm5Ue8xQXW52j6EcfKl1HMTlsiRSNY+eatgfT0ugID2Opk4BufAgY1kECoBwiRnoFiMgoCY9r7+2PyQCXLFUU73a+ISaxmbHnxe1WZ+2LHDaKa4leHn7A/yAfGUDnPFQ5tYNk4rgyk0ypLXXU8X66Ilm2P9FZstFfGLMWuD9Spo6qtTsFjYAPLOdp9AiyWDxRLWRTTu62RLMYd41mgojb7VpvEUo8r9OG6uqY/gt6yPRUgtkdB97GeNVDBspt3/ZylrusySz21ktbBZtkXI9zsyVpfclYylrJYBdjkSFnxdX1yBEDY7u8f4pgPxT6mNlid5Q376DCWyWRS3vHkYjKdEjvun0XFAheDMDskGUvam3aYnUuFZd+Q/sMngmUsEOqS5up7ZXoVLJ3w7P9kqBKsiU3Uli8M+oROB3x+XlJ13ZzgvW+lUYeDtTvzU0c/Faaad5GEZIhUrm+Se5xwEzOPdJgMUyXtBueTPAWQcmjyo2YBvhp4V9ad6uw++JQQh1VXB7dvfwjC0tTtZrZcxvTIMr9u1Xm2WGHlO56IxZUdjyXuClkXVxfbkUvKxrRcxMF6W71N2j2A+V/sO4AlfFZcF5SvNirno2LHE5zPHt7Wbf1Y3fEUZoT3eWQDARmbuMUiwTeuJdNDbuFhG/5LMXT1buc4tp8x8TafZH0ADLzk2OyDg9B9JNaUzqbfkGOZmFTeyzNKLEdDDOK3KTXK0AJDrbd5nKnHF1qo3O4H6W5BmD1NOweOHADLGmy44xFroMDfy3/kO36KZJai0A6Hlbc6GVSMhUYwYdpP4nGqaeeyGxH1kY8pc1OXt735OECPdP7UHOC35DEWy0UJm3tB1fbLuQbi42qGCSoo9AtnKE52yWkJYkoeT5x+TyFWrpXkrmiU5cp9CRNPYFlYxvDQbYtH8XVqs+Pht+BGmnqQKJt7CrP8b0yvnZ+lszYVRJO/fkX7hni9K1lGqPAKsFguzRyzkTlvxSnOSukCLl1BOGgZOwMXGRqkKLlogRBEy2V2MafbEWoBbxf7JCQx2R+11gtf/75g0Xqm1g0iJ4Ks8TXGcp40Jze5axYLgHNhdnj5inugV109XiD7y78V13Dc1yr/TxX2W6a++7DvZ0bybcK+qut2CO4jlY+yjI9t8iBoinQuqqK9jaocAF9lEgGbZUhBrg0f852kcSIvWqXX/wD8ZVSoX5KYzwAAAABJRU5ErkJggg=="
ADV = {'0': 11, '1': 7, '2': 10, '3': 10, '4': 11, '5': 10, '6': 12, '7': 9, '8': 11, '9': 13, 'K': 10}                # width of every character
GH, GW = 23, 15
MIN_CHAR = 0.62            # how similar a digit must be (0-1)
MIN_FRAME = 0.5            # how similar a slot border must be (0-1)
MIN_ICON = 0.76            # how similar an icon in a free slot must be (0-1)
FLUX = "Thaumaturgic Flux"
ROMAN = {"XIII": 13, "XIV": 14, "XV": 15, "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20}


def _png(text, flag=0):
    import cv2
    return cv2.imdecode(np.frombuffer(base64.b64decode(text), np.uint8), flag)


def _ncc(a, b, w):
    s = w.sum()
    a = a - (a * w).sum() / s
    b = b - (b * w).sum() / s
    return float((a * b * w).sum() / np.sqrt((a * a * w).sum() * (b * b * w).sum() + 1e-6))


# ---------- how many ----------
class Counts:
    def __init__(self):
        m, w = _png(GLYPH).astype(np.float32), _png(GLYPH_W).astype(np.float32) / 255
        self.g = {c: (m[:, i * GW:(i + 1) * GW], w[:, i * GW:(i + 1) * GW]) for i, c in enumerate(CHARS)}

    def _one(self, p, x, y, chars, shifts):
        best = (-1, "", 0)
        for ch in chars:
            m, w = self.g[ch]
            for dx in shifts:
                if x + dx < 0:
                    continue
                a = p[y:y + GH, x + dx:x + dx + GW]
                if a.shape != m.shape:
                    continue
                s = _ncc(a, m, w)
                if s > best[0] and np.median(a[(m > 200) & (w > .3)]) >= 165:       # digits are white
                    best = (s, ch, x + dx)
        return best

    def read(self, img, slot):
        """Text in the corner of a slot: "", "7", "103", "49.7K"."""
        _, x, y, w, h = slot
        small = w < 77
        x, y = x + (5 if small else 6), y + (2 if small else 4)
        p = img[max(0, y):y + GH + 6, x:x + 76].min(2).astype(np.float32)
        if p.shape[0] < GH + 6:
            return ""
        # nothing white in the corner: empty slot (fast way out)
        if (p[4:22, 3:16] > 165).sum() < 12:
            return ""
        first = (-1,)
        for r in ((0,), (-1, 1), (-2, 2)):
            for dy in (0, -1, 1, -2, 2):
                b = self._one(p, 3, 3 + dy, "123456789", r) + (3 + dy,)
                if b[0] > first[0]:
                    first = b
            if first[0] > 0.85:
                break
        if first[0] < MIN_CHAR:
            return ""
        _, ch, x, y = first
        out = ch
        x += ADV[ch]
        while len(out) < 6:
            s, ch, xx = self._one(p, x, y, CHARS, (-1, 0, 1))
            if s < MIN_CHAR:                    # "49.7K"
                s, ch, xx = self._one(p, x, y, CHARS[:10], range(1, 9))
                if s < MIN_CHAR:
                    break
                s, _, _ = self._one(p, xx + ADV[ch], y, "K", (-2, -1, 0, 1, 2))
                if s >= MIN_CHAR:
                    out += "." + ch + "K"
                break
            out += ch
            x = xx + ADV[ch]
            if ch == "K":
                break
        return out


def to_number(text):
    return float(text[:-1]) * 1000 if text.endswith("K") else float(text or 0)


OWN = {t: {s[0] for s in slots if s[0] != "*"} for t, slots in LAYOUTS.items()}    # items with their own slot
OWN["idols"] = OWN["idols"] | OWN["idols6"]
EARN_TAB = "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"
EARN_EMPTY = "iVBORw0KGgoAAAANSUhEUgAAADQAAAA0CAAAAADgE0Q3AAAEdUlEQVRIDV3BAXIbRxJFwfeqewYgKdux97/kamVKAGa6/oKUQuFwplOGNwITks0QGAjUCi1B1hr7+aCSa8eNzHPFILCbhBpJCeQDgdEP5oomYzvcndtXIBSM2UQtO4CNgY417yuxkvjXzX2MW0cwMoSuMRaPRQDH3NeZZOaIGExdncRmiCcMQc2jMUDQi91E1xoo9CoHWmCyUgOoeX+IEpsI2+y0rjWKCg1uUELI4aWxX388AHmqBEK93Y0cGYVBnCpPrrOui7X3DVSgQp7Iy3xI3XvONoAbylPGj3E9zev/2lRRhoROyPhyq/joCwTBSVUggx/z5Z697wFmAV10J8B1nNQ9+xIjXg+caRn3cTmljzj4hxWoLez387oSXfH1CBpTtXWHPuLgN7MCY29rHN3VdnSrRdXYMo9xLOgjDoMBg5yBsa+ac22P+ciROCuOisCoY1XuMIzyFEiH7KPHvrqJro61CYhux8g59q9kCBUJ5An+fGTYYxFWxIsRirCtsr3+dzkiRfjQdOo/twZtkwZ8OypSwlHLfBlfzxpQQsJTer1d13sy1sWkIV6awTjPECLFtnryi4k588f3dChwk9Buw1r1WBg+uRH5JZrF4ilFcBZzeV0THg1Fo1AKQZ6CQVZ1mkqAsSfuGTX+BgagoAQkfDAUdBJCCHzp013oFVFRkJ8aAYEApiEfthl3yRkGRhTkU/gkT+EphE4yNt1htThoUZBPIRoEbIgxdCc1hpfMe6uVWDzJv8kSWJo0cPFl7e/4hCAg/2YCdgysmKtj7O9YQtEFyCf5KTxFaGLXInlxjrpRglAG5JP8FIgGOhJXwptbxpEqpYtflH8KNGJDd+DVLfstVkkrQeSD/JaEaJDupq7WuNwXVdhKECUgvy0+CLG7mbvDuX3vUgMCGooPBkggkQjSK345nGu8/TgUBfmk8mQgdARJeOp2vv5wO+vKrQtGAAmKQiqQ0KAhsAh19eZ2um2PI7InoI1CCgTSJmgIWcDc1+lWh9d5OwIIZAiK/JSOnAIBs70cD3w5gLf6cTQIKILKU0ik2xCe3F/6HZ2jW1/NoylG9R1QEFoSqmurHAHHpd8j7msmcV49Kbov31rAWCQQTP66VwUqt1PATes0RQXC3g8gopKQyDgvdcSq1YTMdltuNpoIvHxfQkQkkMj2mC+3pBKCcjoXlrNIY3h5byQoJphgtW83WnHRLLycDYph324170giUiQk1BrsZy5HVhIC7gcVJGxj3MZ2qw6IQjBtLK73vvRxMIBEsWir25f6Pv/4dkq1iEQSdG1v7+fr4x4ngVh+CPKYl4O9vjeIYgw0mccbB/VoqgiUG4qyPB3C27eED0L4JH++x250kIBTCopl9zA16nzIBwmftpET0uhIADcQi1UdLNZL/R0EoSXCl/5esiKO8OQf90aLPHVVMsaqc4m6IOPlPs4uc2qGJo1vM+dRQNJtQfUY4REj8Rp6gXWsUT2BtU23yfXrGHHRbQEF03mmZzNPFmnJSsk0WX/e/g8oeUO/GR1MdwAAAABJRU5ErkJggg=="
PLATE = 290, 80, 90, 26     # a piece of the golden plate with the title: the same in every tab
# played with a controller: the same slots, but the panel lies elsewhere and the plate has the name and the colour
# the player gave to the tab. So the stash is recognised by the iron clasp left of the plate.
PAD = 300, 54               # how much further right and lower everything lies
PAD_CLASP = 352, 108, 128, 108   # (all divide by 4: exact at 1080) where to look for the clasp (a few pixels more than the picture of it)
CLASP = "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"


def is_open(img):
    """img: BGR picture of PLATE. Almost all gold = the stash may be open. Costs next to nothing."""
    a = img.astype(np.int16)
    return float(((a[..., 2] > 120) & (a[..., 2] - a[..., 0] > 30)).mean()) > .8


# the shop of Ange lies 65 px further right than the stash, and its cells are 3% bigger than with a mouse
PAD_SHOP = 32               # the clasp this much further right than in the stash = it is the shop
PAD_WORD = 187, 24, 190, 42      # the word "Earnings" on the plate, counted from the clasp
PAD_GRID = -48, 165, 872, 800     # the cells of Earnings, counted from the clasp
PAD_STEP = 72.27
WORD = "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"


def is_earnings_pad(img):
    """img: BGR picture of PAD_WORD. The other tabs of the shop hold things that are still for sale."""
    import cv2
    w = _png(WORD)
    a = cv2.resize(cv2.cvtColor(np.ascontiguousarray(img), cv2.COLOR_BGR2GRAY), PAD_WORD[2:], interpolation=cv2.INTER_LINEAR)
    return a.std() > 5 and cv2.minMaxLoc(cv2.matchTemplate(a, w, cv2.TM_CCOEFF_NORMED))[1] > .75


def pad_earnings(img):
    """img: BGR picture of PAD_GRID. The same cells as they would lie with a mouse, for Earnings.look: (cut out
    as they are, because the numbers have the same size as everywhere; the whole cells made smaller, for the icons)."""
    import cv2
    if img.shape[:2] != (PAD_GRID[3], PAD_GRID[2]):
        img = cv2.resize(img, PAD_GRID[2:], interpolation=cv2.INTER_AREA if img.shape[0] > PAD_GRID[3] else cv2.INTER_CUBIC)
    out, whole, e = np.zeros((H, W, 3), np.uint8), np.zeros((H, W, 3), np.uint8), Earnings
    for r in range(11):
        for c in range(12):
            x, y = round(c * PAD_STEP), round(r * PAD_STEP)
            X, Y = e.X + c * e.STEP, e.Y + r * e.STEP
            out[Y:Y + e.STEP, X:X + e.STEP] = img[y:y + e.STEP, x:x + e.STEP]
            whole[Y:Y + e.CELL, X:X + e.CELL] = cv2.resize(img[y + 2:y + 74, x + 4:x + 76], (e.CELL, e.CELL), interpolation=cv2.INTER_AREA)
    return out, whole


def is_open_pad(img):
    """img: BGR picture of PAD_CLASP. None, or where the slots begin, counted from the corner of this picture: one
    pixel matters for the frames of the slots, and on every screen the panel is rounded in its own way."""
    import cv2
    global _clasp
    if _clasp is None:
        _clasp = _png(CLASP)
    a = cv2.cvtColor(np.ascontiguousarray(img), cv2.COLOR_BGR2GRAY)
    if a.shape != (PAD_CLASP[3], PAD_CLASP[2]):
        a = cv2.resize(a, PAD_CLASP[2:], interpolation=cv2.INTER_AREA if a.shape[0] > PAD_CLASP[3] else cv2.INTER_CUBIC)
    if a.std() < 5:                             # one colour fits every pattern
        return None
    m = cv2.matchTemplate(a, _clasp, cv2.TM_CCOEFF_NORMED)
    _, best, _, (x, y) = cv2.minMaxLoc(m)
    if 0 < x < m.shape[1] - 1 and 0 < y < m.shape[0] - 1:     # between the pixels: the top of a parabola
        (l, r), (u, d) = m[y, [x - 1, x + 1]], m[[y - 1, y + 1], x]
        x, y = x + float((l - r) / (2 * (l + r - 2 * best) - 1e-9)), y + float((u - d) / (2 * (u + d - 2 * best) - 1e-9))
    return (x + PAD[0] - 356, y + PAD[1] - 114) if best > .7 else None      # 356, 114: the clasp at 2560x1440


_clasp = None


# ---------- which tab ----------
class Tabs:
    def __init__(self):
        self.ring = {}
        for s, t in FRAME.items():
            m = np.ones((s, s), bool)
            m[8:-8, 8:-8] = False
            v = _png(t).astype(np.float32)[m]
            v -= v.mean()
            self.ring[s] = (m, v / np.sqrt((v * v).sum()))

    def frame(self, gray, slot):
        """Is the border of this slot visible? (a tooltip or another window hides it)"""
        _, x, y, w, h = slot
        if w > 80 or h > 80:                    # the few big slots: look at two corners
            s = 81
            m, v = self.ring[s]
            half = np.zeros((s, s), bool)
            half[:8, :60] = half[:60, :8] = True
            a = gray[y - 1:y - 1 + s, x - 2:x - 2 + s]
            if a.shape != (s, s):
                return 0
            a = a[half].astype(np.float32)
            t = np.zeros((s, s), np.float32)
            t[m] = v
            b = t[half]
            return _ncc(a, b, np.ones_like(b))
        s = 74 if w < 77 else 81
        x -= 1
        best = -1
        m, v = self.ring[s]
        for dy in (0, -1, 1):
            for dx in (0, -1, 1):
                a = gray[y + dy:y + dy + s, x + dx:x + dx + s]
                if a.shape != (s, s):
                    continue
                a = a[m].astype(np.float32)
                a -= a.mean()
                c = float((a * v).sum() / np.sqrt((a * a).sum() + 1e-6))
                best = max(best, c)
            if best > 0.7:
                break
        return best

    def find(self, gray, last=None):
        """(tab, [is the slot visible]) or (None, None). `last`: the tab seen a moment ago."""
        order = ([last] if last else []) + [k for k in LAYOUTS if k != last]
        for k in order:
            slots = LAYOUTS[k]
            need = 0.45 if k == last else 0.8   # a tooltip may hide a part of a tab we already know
            probe = slots[::max(1, len(slots) // 10)]
            if sum(self.frame(gray, s) >= MIN_FRAME for s in probe) < need * 0.75 * len(probe):
                continue
            seen = [self.frame(gray, s) >= MIN_FRAME for s in slots]
            if sum(seen) >= need * len(slots):
                other = TWINS.get(k)
                if other:                       # which of the two layouts? only the places that differ count
                    also = [self.frame(gray, s) >= MIN_FRAME for s in LAYOUTS[other]]
                    mine = sum(v for s, v in zip(slots, seen) if s not in LAYOUTS[other])
                    if sum(v for s, v in zip(LAYOUTS[other], also) if s not in slots) > mine:
                        return other, also
                return k, seen
        return None, None


# ---------- icons (only for free slots and as a second check of the tab) ----------
def fetch(folder, name, url, agent):
    """The picture of an item: from the folder, or once from poe.ninja. Returns the path."""
    path = os.path.join(folder, re.sub(r"[^A-Za-z0-9]+", "_", name) + ".webp")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        req = urllib.request.Request(url, headers=agent)
        with urllib.request.urlopen(req, timeout=15) as r:
            data = r.read()
        tmp = f"{path}.{threading.get_ident()}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    return path


class Icons:
    """Item pictures are downloaded once from poe.ninja to the folder "ikony"."""
    def __init__(self, folder, agent):
        self.folder, self.agent = folder, agent
        self.img = {}                   # name -> (RGBA 52x52, width / height)
        self.small = {}
        self.busy = False

    def load(self, urls):
        """urls: {item name: address}. Runs in the background."""
        if self.busy or not urls:
            return
        self.busy = True
        threading.Thread(target=self._load, args=(dict(urls),), daemon=True).start()

    def _load(self, urls):
        import cv2
        from concurrent.futures import ThreadPoolExecutor
        os.makedirs(self.folder, exist_ok=True)

        def one(item):
            name, url = item
            if name in self.img or not url.startswith("https://"):
                return
            try:
                path = fetch(self.folder, name, url, self.agent)
                a = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
                if a is None or a.ndim != 3:
                    os.remove(path)
                    return
                if a.shape[2] == 3:
                    a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
                self.add(name, a)
            except Exception:
                pass
        try:
            with ThreadPoolExecutor(6) as ex:
                list(ex.map(one, urls.items()))
        finally:
            self.busy = False

    def add(self, name, bgra):
        import cv2
        ar = bgra.shape[1] / bgra.shape[0]
        a = cv2.resize(bgra, (52, 52), interpolation=cv2.INTER_AREA)
        self.small[name] = self._tiny(a[..., :3] * (a[..., 3:] / 255.0))
        self.img[name] = (a, ar)

    @staticmethod
    def _tiny(rgb):
        import cv2
        t = cv2.resize(rgb.astype(np.float32), (13, 13), interpolation=cv2.INTER_AREA)
        t[:4, :5] = 0                             # the count is written here
        t[9:] = 0                                 # tier numbers and our price
        t = t[:9]
        t = t - t.mean()
        return (t / np.sqrt((t * t).sum() + 1e-6)).ravel()

    def score(self, cell, name):
        """How similar is the picture in the slot to this item (0-1)? Looks at the upper 2/3 only."""
        import cv2
        a4, ar = self.img[name]
        h, w = cell.shape[:2]
        a = cell.astype(np.float32)
        best = -1
        for f in (.74, .8, .86, .92):
            th, tw = int(h * f), int(h * f * ar)
            if tw > w - 2:
                tw = int(w * f)
                th = int(tw / ar)
            t = cv2.resize(a4, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32)
            al = t[..., 3] / 255
            m = (al > .55).astype(np.float32)
            m[:int(h * .27), :int(w * .34)] = 0
            cut = int(h * .62) - (h - th) // 2
            m = m[:cut]
            if m.sum() < 60:
                continue
            t = (t[..., :3] * al[..., None])[:cut]
            r = cv2.matchTemplate(a[:int(h * .66)], t, cv2.TM_CCOEFF_NORMED, mask=np.repeat(m[..., None], 3, 2))
            r[~np.isfinite(r)] = -1
            _, v, _, (x, y) = cv2.minMaxLoc(r)
            c, q = a[y:y + cut, x:x + tw][m > 0], t[m > 0]
            c = c - np.percentile(c, 3)
            best = max(best, .6 * v + .4 * float((c * q).sum() / np.sqrt((c * c).sum() * (q * q).sum() + 1)))
        return best

    def name(self, cell):
        """Which item is it? None when nothing fits well enough."""
        h, w = cell.shape[:2]
        k = max(3, int(h * .07))
        t = self._tiny(cell[k:-k, k:-k])
        small = list(self.small.items())
        near = sorted(small, key=lambda s: -float((s[1] * t).sum()))[:40]
        if not near:
            return None
        s, n = max((self.score(cell, n), n) for n, _ in near)
        if n.startswith(FLUX):
            if s < 0.68:
                return None
            level = roman(cell)
            return f"{FLUX} (Level {level})" if level else None
        return n if s >= MIN_ICON else None


def roman(cell):
    """The level in the lower right corner (XIII-XX) or None."""
    import cv2
    h, w = cell.shape[:2]
    y0 = int(h * .6)
    a = cell[y0:int(h * .92), int(w * .15):int(w * .95)].min(2)
    n, _, st, _ = cv2.connectedComponentsWithStats((a > 165).astype(np.uint8), connectivity=8)
    parts = sorted((int(x), int(ww), int(hh), int(y), i) for i, (x, y, ww, hh, area) in enumerate(st) if i and 11 <= hh <= 18)
    lab = cv2.connectedComponents((a > 165).astype(np.uint8), connectivity=8)[1]
    text = ""
    for x, ww, hh, y, i in parts:
        if ww <= 5:
            text += "I"
        else:
            foot = np.where(lab[y + hh - 2:y + hh, x:x + ww] == i)[1]
            text += "V" if foot.size and foot.max() - foot.min() < ww * .55 else "X"
    m = re.search(r"X(?:X|IX|IV|V?I{0,3})$", text)
    return ROMAN.get(m.group(0)) if m else None


# ---------- the money in the shop ----------
def family(name):
    """Greater and Perfect orbs look almost the same as the ordinary one: here they are one thing."""
    return re.sub(r"^(?:Lesser|Greater|Perfect) ", "", name)


class Earnings:
    """The "Earnings" tab in the shop of Ange: 12 x 12 cells of 70 px, only the first 11 rows are read."""
    TAB = 345, 125, 300, 42                 # the title of the tab; lit up = this tab is open
    X, Y, STEP, CELL = 23, 229, 70, 69

    def __init__(self, counts, icons):
        self.counts, self.icons = counts, icons
        self.tab, self.empty = _png(EARN_TAB), _png(EARN_EMPTY)
        self.key, self.was = None, None
        self.names = {}                     # cell -> (picture, what it is)
        self.at = set()                     # cells with money in the last good picture

    def look(self, img, faces=None):
        """img: BGR picture of the panel. faces: the same for the icons; given = the tab was checked already. None: this tab is not open. Otherwise (money, sure): {family: quantity}."""
        import cv2
        x, y, w, h = self.TAB
        t = cv2.cvtColor(img[y - 3:y + h + 3, x - 3:x + w + 3], cv2.COLOR_BGR2GRAY)
        if faces is None and (t[3:-3, 3:-3].mean() < 118 or cv2.minMaxLoc(cv2.matchTemplate(t, self.tab, cv2.TM_CCOEFF_NORMED))[1] < .93):
            return None
        grid, face = (a[self.Y:self.Y + 11 * self.STEP, self.X:self.X + 12 * self.STEP] for a in (img, img if faces is None else faces))
        if self.key is not None and self.was and np.abs(grid[::3, ::3].astype(np.int16) - self.key).max() < 14:
            return self.was                 # nothing has changed
        money, at, sure = {}, set(), bool(self.icons.img)
        gray = cv2.cvtColor(grid, cv2.COLOR_BGR2GRAY)
        # all the cells at once: most of them are empty and lie exactly on the pattern
        q = gray.reshape(11, self.STEP, 12, self.STEP).transpose(0, 2, 1, 3)[:, :, 8:60, 8:60].astype(np.float32)
        e = self.empty.astype(np.float32) - self.empty.mean()
        q = q - q.mean((2, 3), keepdims=True)
        empty = (q * e).sum((2, 3)) / np.sqrt((q * q).sum((2, 3)) * (e * e).sum() + 1) > .6
        for r in range(11):
            for c in range(12):
                if empty[r, c]:
                    continue
                cx, cy = c * self.STEP, r * self.STEP
                cell = gray[cy:cy + self.CELL, cx:cx + self.CELL]
                if cv2.minMaxLoc(cv2.matchTemplate(cell, self.empty, cv2.TM_CCOEFF_NORMED))[1] > .6:
                    continue
                text = next(filter(None, (self.counts.read(img, ("", self.X + cx + d, self.Y + cy - 2, self.CELL, self.CELL))
                                          for d in (0, -1, 1))), "")
                name = None
                if text:                    # the same thing as a moment ago? then its name is known
                    old = self.names.get((r, c))
                    if old is None or np.abs(old[0] - cell.astype(np.int16)).mean() > 4:
                        old = self.names[r, c] = cell.astype(np.int16), self.name(face[cy:cy + self.CELL, cx:cx + self.CELL])
                    name = old[1]
                if name:
                    at.add((r, c))
                elif text or (r, c) in self.at:    # money that cannot be recognised or lies under a description;
                    sure = False                   # a name from Discord over an empty cell does not matter
                if name:
                    money[name] = money.get(name, 0) + to_number(text)
        if sure:
            self.at = at
        self.key, self.was = grid[::3, ::3].astype(np.int16), (money, sure)
        return self.was

    def name(self, cell):
        best = {}
        for n in OWN["currency"]:
            if n in self.icons.img:
                best[family(n)] = max(best.get(family(n), 0), float(self.icons.score(cell, n)))
        top = sorted(best.items(), key=lambda b: -b[1])[:2]
        return top[0][0] if len(top) == 2 and top[0][1] > .64 and top[0][1] - top[1][1] > .05 else None


# ---------- everything together ----------
class Stash:
    def __init__(self, folder, agent):
        self.counts, self.tabs, self.icons = Counts(), Tabs(), Icons(folder, agent)
        self.last, self.low = None, 0   # the tab, and how much lower it lies (0 or FOLDER)
        self.cache = {}                 # corner picture of a slot -> count
        self.free = {}                  # free slot -> (picture, item)
        self.checked = {}               # tab -> was it confirmed by icons
        self.no, self.skipped = None, 0 # small picture of something that is not a tab we know
        self.full = None                # what is known for sure after look(): (tab, {name: count}, all free slots read)

    def look(self, img):
        """img: BGR picture of the panel (W x H). Returns (tab, items, wait).
        items: [(name or None, count, slot)]. wait: a new item appeared in a free slot, so our
        own price must be taken off it before it can be recognised."""
        import cv2
        self.full = None
        if self.last is None:                   # a shop or another window: do not search the same picture all the time
            small = img[::6, ::6, 1].astype(np.int16)
            if self.no is not None and self.skipped < 12 and (np.abs(small - self.no) > 16).mean() < .003:
                self.skipped += 1
                return None, [], False
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        for low in (self.low, FOLDER - self.low):
            tab, seen = self.tabs.find(gray[low:], self.last if low == self.low else None)
            if tab:
                break
        else:
            low = self.low
        if tab != self.last or low != self.low:
            self.last, self.low = tab, low
            self.cache.clear()
            self.free.clear()
            return tab, [], tab is not None     # next time: read it without the prices of the old tab
        if not tab:
            self.no, self.skipped = small, 0
            return None, [], False
        img = img[low:]
        items, wait = [], False
        full, hidden, free_known = {}, set(), True
        for i, (slot, ok) in enumerate(zip(LAYOUTS[tab], seen)):
            n, x, y, w, h = slot
            if not ok:                          # under a tooltip or another window: not empty, only unknown
                hidden.add(n)
                continue
            corner = img[y + 4:y + 32, x + 4:x + 66]
            old = self.cache.get(i)
            if old is not None and np.abs(corner.astype(np.int16) - old[0]).max() < 12:
                text = old[1]
            else:
                text = self.counts.read(img, slot)
                self.cache[i] = (corner.astype(np.int16), text)
            if not text:
                self.free.pop(i, None)
                if n != "*":
                    full.setdefault(n, 0.0)
                continue
            if n == "*":
                cell = img[y:y + h, x:x + w]
                top = cell[int(h * .3):int(h * .62), 8:-8].astype(np.int16)
                f = self.free.get(i)
                if f is None or np.abs(top - f[0]).mean() > 6:
                    if f is not None:
                        self.free.pop(i)
                        wait = True
                        continue
                    if not self.icons.img:
                        free_known = False
                        continue                # pictures still downloading
                    f = self.free[i] = (top, self.icons.name(cell))
                n = f[1]
            items.append((n, to_number(text), slot))
            if n is None:
                free_known = False
            else:
                full[n] = full.get(n, 0.0) + to_number(text)
        if not self._right_tab(tab, img, items):
            return None, [], False
        if not wait and self.icons.img:
            self.full = (TWINS_ONE.get(tab, tab), {n: c for n, c in full.items() if n not in hidden}, free_known and "*" not in hidden)
        return tab, [(n, c, [s[0], s[1], s[2] + low, *s[3:]]) for n, c, s in items], wait

    def _right_tab(self, tab, img, items):
        """Another page could have its slots in the same places: compare a few icons."""
        if self.checked.get(tab):
            return True
        have = [(n, s) for n, _, s in items if n in self.icons.img and s[0] != "*"]
        if len(have) < 1:
            return True
        good = sum(self.icons.score(img[y:y + h, x:x + w], n) > .66 for n, (_, x, y, w, h) in have[:8])
        ok = good >= 0.6 * len(have[:8])
        self.checked[tab] = ok and len(have) >= 4
        return ok

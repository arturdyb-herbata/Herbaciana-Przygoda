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
PLATE = 290, 80, 90, 26     # a piece of the golden plate with the title: the same in every tab


def is_open(img):
    """img: BGR picture of PLATE. Almost all gold = the stash may be open. Costs next to nothing."""
    a = img.astype(np.int16)
    return float(((a[..., 2] > 120) & (a[..., 2] - a[..., 0] > 30)).mean()) > .8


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
            path = os.path.join(self.folder, re.sub(r"[^A-Za-z0-9]+", "_", name) + ".webp")
            try:
                if not os.path.exists(path):
                    req = urllib.request.Request(url, headers=self.agent)
                    with urllib.request.urlopen(req, timeout=15) as r:
                        data = r.read()
                    with open(path + ".tmp", "wb") as f:
                        f.write(data)
                    os.replace(path + ".tmp", path)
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


# ---------- everything together ----------
class Stash:
    def __init__(self, folder, agent):
        self.counts, self.tabs, self.icons = Counts(), Tabs(), Icons(folder, agent)
        self.last, self.low = None, 0   # the tab, and how much lower it lies (0 or FOLDER)
        self.cache = {}                 # corner picture of a slot -> count
        self.free = {}                  # free slot -> (picture, item)
        self.checked = {}               # tab -> was it confirmed by icons
        self.full = None                # what is known for sure after look(): (tab, {name: count}, all free slots read)

    def look(self, img):
        """img: BGR picture of the panel (W x H). Returns (tab, items, wait).
        items: [(name or None, count, slot)]. wait: a new item appeared in a free slot, so our
        own price must be taken off it before it can be recognised."""
        import cv2
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        self.full = None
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

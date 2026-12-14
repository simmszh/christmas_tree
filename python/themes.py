"""Curated color themes for the additive 3D Particle Christmas Tree."""

from dataclasses import dataclass
from typing import Tuple

RGB = Tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    subtitle: str
    bg_color: RGB
    cone_deep: RGB
    cone_mid: RGB
    cone_bright: RGB
    ribbon_core: RGB
    ribbon_halo: RGB
    ring_color: RGB
    star_core: RGB
    star_mid: RGB
    star_outer: RGB
    sparkle_palette: Tuple[RGB, ...]
    space_star_tint: RGB
    firework_palette: Tuple[RGB, ...]


THEMES: Tuple[Theme, ...] = (
    # Theme 1: Closely calibrated to the emerald-jade & warm gold reference
    Theme(
        key="1",
        name="翡翠星光",
        subtitle="Emerald Starlight",
        bg_color=(2, 3, 3),
        cone_deep=(6, 62, 44),
        cone_mid=(16, 155, 108),
        cone_bright=(68, 232, 174),
        ribbon_core=(255, 248, 220),
        ribbon_halo=(235, 178, 74),
        ring_color=(38, 196, 128),
        star_core=(255, 253, 236),
        star_mid=(255, 224, 128),
        star_outer=(220, 152, 46),
        sparkle_palette=(
            (255, 58, 68),    # ruby red
            (255, 172, 48),   # warm amber
            (86, 206, 255),   # ice cyan
            (255, 246, 224),  # warm pearl
        ),
        space_star_tint=(220, 240, 234),
        firework_palette=(
            (255, 222, 118),
            (68, 238, 178),
            (255, 86, 104),
            (108, 218, 255),
        ),
    ),
    Theme(
        key="2",
        name="极光冰蓝",
        subtitle="Aurora Frost",
        bg_color=(2, 4, 8),
        cone_deep=(10, 48, 86),
        cone_mid=(28, 138, 206),
        cone_bright=(108, 226, 255),
        ribbon_core=(246, 254, 255),
        ribbon_halo=(116, 208, 255),
        ring_color=(64, 186, 255),
        star_core=(250, 254, 255),
        star_mid=(156, 232, 255),
        star_outer=(78, 158, 248),
        sparkle_palette=(
            (142, 244, 255),
            (196, 148, 255),
            (255, 250, 255),
            (92, 255, 204),
        ),
        space_star_tint=(224, 242, 255),
        firework_palette=(
            (132, 242, 255),
            (196, 154, 255),
            (106, 255, 214),
            (255, 255, 255),
        ),
    ),
    Theme(
        key="3",
        name="香槟粉金",
        subtitle="Rose Champagne",
        bg_color=(5, 2, 5),
        cone_deep=(78, 22, 52),
        cone_mid=(186, 68, 122),
        cone_bright=(255, 148, 188),
        ribbon_core=(255, 246, 236),
        ribbon_halo=(255, 186, 128),
        ring_color=(232, 108, 158),
        star_core=(255, 250, 244),
        star_mid=(255, 208, 164),
        star_outer=(242, 122, 156),
        sparkle_palette=(
            (255, 122, 168),
            (255, 218, 148),
            (255, 246, 248),
            (226, 148, 255),
        ),
        space_star_tint=(255, 234, 242),
        firework_palette=(
            (255, 146, 188),
            (255, 222, 158),
            (238, 164, 255),
            (255, 248, 248),
        ),
    ),
    Theme(
        key="4",
        name="星际紫霓",
        subtitle="Cosmic Neon",
        bg_color=(3, 2, 8),
        cone_deep=(48, 18, 96),
        cone_mid=(118, 48, 214),
        cone_bright=(68, 236, 248),
        ribbon_core=(255, 240, 255),
        ribbon_halo=(255, 76, 198),
        ring_color=(72, 228, 248),
        star_core=(255, 250, 255),
        star_mid=(118, 244, 255),
        star_outer=(255, 68, 196),
        sparkle_palette=(
            (255, 62, 192),
            (62, 244, 255),
            (255, 232, 78),
            (178, 112, 255),
        ),
        space_star_tint=(232, 232, 255),
        firework_palette=(
            (255, 68, 196),
            (68, 246, 255),
            (255, 234, 82),
            (178, 108, 255),
        ),
    ),
)

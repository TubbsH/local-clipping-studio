"""Independent caption design and font measurement for local exports."""
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from PIL import ImageFont
from pydantic import BaseModel, Field


class CaptionTheme(BaseModel):
    font: Literal['Arial','Impact','Georgia'] = 'Arial'
    font_size: int = Field(default=64, ge=32, le=120)
    bold: bool = True
    color: str = Field(default='#ffffff', pattern=r'^#[0-9a-fA-F]{6}$')
    highlight: str = Field(default='#b8f461', pattern=r'^#[0-9a-fA-F]{6}$')
    outline_color: str = Field(default='#000000', pattern=r'^#[0-9a-fA-F]{6}$')
    outline: int = Field(default=4, ge=0, le=10)
    shadow: int = Field(default=1, ge=0, le=8)
    background: bool = False
    background_color: str = Field(default='#000000', pattern=r'^#[0-9a-fA-F]{6}$')
    background_opacity: int = Field(default=65, ge=0, le=100)
    max_width: int = Field(default=900, ge=400, le=960)
    lines: int = Field(default=1, ge=1, le=2)
    position: Literal['bottom','middle','top'] = 'bottom'


def font_path(name, bold):
    names={'Arial':('arial.ttf','arialbd.ttf'),'Impact':('impact.ttf','impact.ttf'),'Georgia':('georgia.ttf','georgiab.ttf')}
    if name not in names: raise ValueError('Unsupported caption font')
    path=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/names[name][bool(bold)]
    if not path.is_file(): raise ValueError(f'{name} font is unavailable on this computer')
    return path


@lru_cache(maxsize=64)
def measured_font(name,size,bold):
    return ImageFont.truetype(str(font_path(name,bold)),size)


def text_width(text, theme):
    return measured_font(theme.font,theme.font_size,theme.bold).getlength(text)


def ass_color(color, opacity=100):
    rgb=color.lstrip('#')
    return f'&H{round(255*(1-opacity/100)):02X}{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&'.upper()


def style_lines(theme):
    align={'bottom':2,'middle':5,'top':8}[theme.position]
    margin=(1080-theme.max_width)//2
    primary=ass_color(theme.color)
    outline=ass_color(theme.outline_color)
    common=f'{theme.font},{theme.font_size}'
    flags=f'{-1 if theme.bold else 0},0,0,0,100,100,0,0'
    normal=f'Style: Default,{common},{primary},&H000000FF&,{outline},&H90000000&,{flags},1,{theme.outline},{theme.shadow},{align},{margin},{margin},250,1'
    bg=ass_color(theme.background_color,theme.background_opacity)
    box=f'Style: Backdrop,{common},&HFFFFFFFF&,&HFFFFFFFF&,{bg},&HFF000000&,{flags},3,12,0,{align},{margin},{margin},250,1'
    return normal+'\n'+box+'\n'

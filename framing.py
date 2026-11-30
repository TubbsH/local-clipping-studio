"""Independent local framing graphs shared by previews and final exports."""
def crop_region(rect):
    # All dimensions are even to satisfy common H.264 pixel formats.
    return (f'crop=w=trunc(iw*{rect.width}/2)*2:h=trunc(ih*{rect.height}/2)*2:'
            f'x=trunc(iw*{rect.x}/2)*2:y=trunc(ih*{rect.y}/2)*2')


def fill(width, height, x=.5, y=.5):
    return (f'scale={width}:{height}:force_original_aspect_ratio=increase:force_divisible_by=2,'
            f'crop={width}:{height}:x=(iw-ow)*{x}:y=(ih-oh)*{y},setsar=1')


def camera_expression(shots, offset=0, smooth=.35, fallback=.5):
    ordered=sorted(shots,key=lambda s:s.at)
    previous=fallback
    expression=str(fallback)
    for shot in ordered:
        at=shot.at-offset
        if at<=0:
            previous=shot.x;expression=str(shot.x)
            continue
        ramp=str(shot.x) if smooth<=0 else f'({previous}+({shot.x-previous})*min(1,max(0,(t-{at})/{smooth})))'
        expression=f'if(lt(t,{at}),{expression},{ramp})'
        previous=shot.x
    return expression


def framing_graph(options, subtitle=None, width=1080, height=1920, time_offset=None):
    layout = options.layout
    if layout == 'original':
        graph = '[0:v]setsar=1[framed]'
    elif layout in ('vertical', 'fill'):
        graph = f'[0:v]{fill(width,height,options.focus_x,options.focus_y)}[framed]'
    elif layout == 'podcast':
        offset=getattr(options,'start',0) if time_offset is None else time_offset
        center=camera_expression(options.speaker_shots,offset,options.speaker_smooth,options.focus_x)
        graph=(f'[0:v]scale={width}:{height}:force_original_aspect_ratio=increase:force_divisible_by=2,'
               f"crop={width}:{height}:x='clip(iw*({center})-ow/2,0,iw-ow)':y=(ih-oh)*{options.focus_y},setsar=1[framed]")
    elif layout == 'fit':
        # The sharp picture is fitted inside a box of fit_scale x the frame (1 = touches the edges),
        # then placed by focus_x/focus_y (0.5 = centered). Larger than 1 zooms in past the frame edges.
        scale = getattr(options, 'fit_scale', 1.0) or 1.0
        box_w, box_h = max(2, int(width*scale)//2*2), max(2, int(height*scale)//2*2)
        graph = ('[0:v]split=2[bg][fg];'
                 f'[bg]{fill(width,height)},gblur=sigma={max(2,round(width/45))}:steps=2[blurred];'
                 f'[fg]scale={box_w}:{box_h}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[front];'
                 f'[blurred][front]overlay=x=(W-w)*{options.focus_x}:y=(H-h)*{options.focus_y}:shortest=1[framed]')
    elif layout == 'gameplay':
        top_height=height//6*2
        graph = ('[0:v]split=2[face][game];'
                 f'[face]{crop_region(options.facecam)},{fill(width,top_height)}[top];'
                 f'[game]{crop_region(options.gameplay)},{fill(width,height-top_height)}[bottom];'
                 '[top][bottom]vstack=inputs=2[framed]')
    else:
        raise ValueError('Unknown framing layout')
    return graph + (f';[framed]ass={subtitle}[out]' if subtitle else ';[framed]null[out]')

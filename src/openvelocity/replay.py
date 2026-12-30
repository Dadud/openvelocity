"""Offline-only replay for the observed Windows Race joystick input profile."""
from .capture import Frame

# Windows cached HidP capabilities, not a wire capture. See EV-031.
_INPUT_PAGES = {
    0x01: ('0x0001', '0x0009'),
    0x02: ('0x000f',),
    0x24: ('0x01ff',),
    0x67: ('0x01ff',),
}


def replay_input(frames: list[Frame]) -> tuple[list[dict], list[str]]:
    """Walk the input trace in file order. Return metadata only or reject it."""
    events, errors = [], []
    for frame in frames:
        if frame.direction != 'in':
            errors.append(f'frame {frame.index}: replay accepts input only')
        elif not frame.data:
            errors.append(f'frame {frame.index}: missing input report ID')
        elif frame.data[0] not in _INPUT_PAGES:
            errors.append(f'frame {frame.index}: unknown input report ID 0x{frame.data[0]:02x}')
        else:
            rid = frame.data[0]
            events.append({'index': frame.index, 'report_id': f'0x{rid:02x}',
                           'usage_pages': list(_INPUT_PAGES[rid]), 'length': len(frame.data)})
    if not frames:
        errors.append('empty input trace')
    return ([] if errors else events), errors

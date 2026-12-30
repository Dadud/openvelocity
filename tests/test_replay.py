"""Synthetic input fixtures test offline replay; no wheel or vendor data."""
import json

import pytest

from openvelocity.cli import main


@pytest.mark.parametrize('timestamp', ['1e999', 'NaN', '9' * 400, 'true'])
def test_replay_refuses_invalid_timestamp(timestamp, tmp_path, capsys):
    path = tmp_path / 'capture.jsonl'
    path.write_text('{"dir":"in","data":"01","ts":' + timestamp + '}\n', encoding='utf-8')
    assert main(['capture', 'replay', str(path)]) != 0
    assert 'line 1' in capsys.readouterr().err


def test_replay_classifies_input_without_printing_payload(tmp_path, capsys):
    path = tmp_path / 'capture.jsonl'
    path.write_text('\n'.join(json.dumps({'dir': 'in', 'data': data})
                              for data in ('010102', '24616263', '0242', '670405')), encoding='utf-8')
    assert main(['capture', 'replay', str(path)]) == 0
    out = capsys.readouterr().out
    result = json.loads(out)
    assert [item['report_id'] for item in result['events']] == ['0x01', '0x24', '0x02', '0x67']
    assert [item['usage_pages'] for item in result['events']] == [
        ['0x0001', '0x0009'], ['0x01ff'], ['0x000f'], ['0x01ff']]
    assert '24616263' not in out


def test_replay_refuses_unrecognized_or_empty_input_atomically(tmp_path, capsys):
    path = tmp_path / 'capture.jsonl'
    path.write_text('{"dir":"in","data":"0101"}\n{"dir":"in","data":"ff"}\n'
                    '{"dir":"in","data":""}\n', encoding='utf-8')
    assert main(['capture', 'replay', str(path)]) != 0
    result = capsys.readouterr()
    assert not result.out
    assert 'frame 1' in result.err and 'frame 2' in result.err


def test_replay_refuses_malformed_container_without_traceback(tmp_path, capsys):
    path = tmp_path / 'capture.jsonl'
    path.write_text('{"dir":[],"data":"01"}\n', encoding='utf-8')
    assert main(['capture', 'replay', str(path)]) != 0
    assert 'line 1' in capsys.readouterr().err


def test_replay_has_no_output_report_path(tmp_path, capsys):
    path = tmp_path / 'capture.jsonl'
    path.write_text('{"dir":"out","data":""}\n', encoding='utf-8')
    assert main(['capture', 'replay', str(path)]) != 0
    assert 'input only' in capsys.readouterr().err

"""The script a cell runs holds JavaScript values, whatever Python values it was given."""

import io
import json
import wave

import numpy as np
import pytest

from oui.multi_time_vis import jsobj_of_audio
from oui.multi_time_vis.base import single_time_vis, time_vis
from oui.splatter import splatter, splatter_raw


def _args(jsobj):
    """The arguments of the one call in the script, read as JSON (which also takes NaN)."""
    call = jsobj.data[jsobj.data.index('(') + 1 : jsobj.data.rindex(')')]
    return json.loads('[' + call.replace('element.get(0)', '0', 1) + ']')[1:]


def test_splatter_takes_a_numpy_array():
    points = np.random.default_rng(0).random((5, 3))
    pts, options = _args(splatter(points))
    assert [p['fv'] for p in pts] == points.tolist()
    assert options['height'] == 200


def test_splatter_writes_a_missing_tag_as_null():
    pts, _ = _args(splatter_raw([{'fv': [1, 2], 'tag': None}, {'fv': [3, 4], 'tag': 'a'}]))
    assert [p['tag'] for p in pts] == [None, 'a']


def test_a_title_keeps_its_words():
    _, props = _args(single_time_vis([1, 2, 3], title='True or None?', enable_playback=False))
    assert props['title'] == 'True or None?'
    assert props['enable_playback'] is False
    assert props['chart_type'] is None


def test_several_channels_with_numpy_values_and_a_gap():
    channels, props = _args(time_vis([[np.float64(0.5), np.float64('nan')], [np.int64(1), 2]], {'title': 'None'}))
    assert channels[0]['data'][0] == 0.5 and np.isnan(channels[0]['data'][1])
    assert channels[1]['data'] == [1, 2] and channels[1]['bargraphMax'] == 2
    assert props == {'title': 'None'}


def _wav(frames):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as f:
        f.setnchannels(frames.shape[1])
        f.setsampwidth(2)
        f.setframerate(8000)
        f.writeframes(frames.astype('<i2').tobytes())
    return buffer.getvalue()


@pytest.mark.parametrize('source', ['wfsr', 'wav'])
def test_stereo_is_shown_as_the_mean_of_its_channels(source):
    frames = np.array([[100, 300], [-100, -300], [32767, 32767]], dtype='int16')
    if source == 'wav':
        pytest.importorskip('soundfile')
        source = _wav(frames)
    else:
        source = (frames, 8000)
    channel, _ = _args(jsobj_of_audio(source))
    assert channel['wf'] == [200, -200, 32767]

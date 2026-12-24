"""The script a cell runs holds JavaScript values, whatever Python values it was given."""

import io
import json
import wave

import numpy as np
import pytest

from oui.confusion_chords import chord_chart
from oui.multi_time_vis import jsobj_of_audio
from oui.multi_time_vis.base import single_time_vis, time_vis
from oui.splatter import splatter, splatter_raw
from oui.util import to_js


def _args(jsobj):
    """The arguments of the one call in the script, read as JSON (which also takes NaN)."""
    call = jsobj.data[jsobj.data.index('(') + 1 : jsobj.data.rindex(')')]
    return json.loads('[' + call.replace('element.get(0)', '0', 1) + ']')[1:]


def test_splatter_takes_a_numpy_array():
    points = np.random.default_rng(0).random((5, 3))
    pts, options = _args(splatter(points))
    assert [p['fv'] for p in pts] == points.tolist()
    assert options['height'] == 200


def test_splatter_takes_float32_points_and_integer_labels():
    points = np.eye(3, dtype='float32')
    pts, options = _args(splatter((points, np.array([1, 2, 1])), nodeSize=np.int64(3)))
    assert [p['fv'] for p in pts] == points.tolist()
    assert [p['tag'] for p in pts] == [1, 2, 1]
    assert options['nodeSize'] == 3


def test_splatter_refuses_points_that_are_nowhere():
    for value in (float('nan'), float('inf')):
        with pytest.raises(ValueError, match='finite'):
            splatter_raw([{'fv': [1, 2]}, {'fv': [3, value]}])


def test_splatter_writes_a_missing_tag_as_null():
    pts, _ = _args(splatter_raw([{'fv': [1, 2], 'tag': None}, {'fv': [3, 4], 'tag': 'a'}]))
    assert [p['tag'] for p in pts] == [None, 'a']


def test_a_title_keeps_its_words():
    _, props = _args(single_time_vis([1, 2, 3], title='True or None?', enable_playback=False))
    assert props['title'] == 'True or None?'
    assert props['enable_playback'] is False
    assert props['chart_type'] is None


def test_no_text_can_end_the_script():
    jsobj = single_time_vis([1, 2, 3], title='</script><b>x')
    assert '</script' not in jsobj.data
    assert _args(jsobj)[1]['title'] == '</script><b>x'


def test_several_channels_with_numpy_values_and_a_gap():
    channels, props = _args(time_vis([[np.float64(0.5), np.float64('nan')], [np.int64(1), 2]], {'title': 'None'}))
    assert channels[0]['data'][0] == 0.5 and np.isnan(channels[0]['data'][1])
    assert channels[1]['data'] == [1, 2] and channels[1]['bargraphMax'] == 2
    assert props == {'title': 'None'}


def test_a_gap_has_no_height():
    nan = float('nan')
    channel, _ = _args(single_time_vis([nan, 2, 1]))
    assert channel['bargraphMax'] == 2
    channel, _ = _args(single_time_vis([nan]))
    assert 'bargraphMax' not in channel


def test_chord_chart_takes_a_numpy_matrix():
    script = chord_chart([[np.float64(0.5), None], [1, 2]]).data
    assert 'chordChart(element.get(0), [[0.5, null], [1, 2]])' in script


def test_a_value_javascript_has_no_form_for_is_refused():
    with pytest.raises(TypeError, match='longdouble'):
        to_js({'x': np.longdouble(1)})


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


def test_stereo_of_another_integer_type_holds_int16_values_like_mono():
    frames = np.array([[100, 300], [500, 700]], dtype='int32')
    assert _args(jsobj_of_audio((frames, 8000)))[0]['wf'] == [200, 600]
    with pytest.raises(ValueError, match='int16 range'):
        jsobj_of_audio((frames * 1000, 8000))


@pytest.mark.parametrize('dtype', ['int16', 'float32'])
def test_channels_first_is_refused_not_drawn_wrong(dtype):
    with pytest.raises(ValueError, match='transpose'):
        jsobj_of_audio((np.zeros((2, 100), dtype=dtype), 8000))


def test_a_clip_shorter_than_its_channels_is_still_audio():
    frames = np.array([[100, 300]], dtype='int16')
    assert _args(jsobj_of_audio((frames, 8000)))[0]['wf'] == [200]

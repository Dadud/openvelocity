from openvelocity import dgus_pages


def catalog():
    pages = [
        {'index': 0, 'offset': 0x4000, 'controls': [
            {'offset': 0x4000, 'type': 0, 'vp': 6553, 'details': {'icon_library': 16, 'icon_bounds': [9, 9]}},
            {'offset': 0x4020, 'type': 17, 'vp': 4100, 'details': {'box': [19, 122, 415, 178], 'text_length_bytes': 2}},
            {'offset': 0x4040, 'type': 16, 'vp': 4399, 'details': {'origin': [189, 216], 'color_rgb565': 65535,
                                                                   'font_id': 0, 'font_x_dots': 32}},
            {'offset': 0x4060, 'type': 9, 'vp': 1, 'details': {}},
        ]},
    ]
    show = {'pages': pages, 'known_type_names': {0: 'variable icon', 16: 'numeric data',
                                                 17: 'text', 9: 'unknown(9)'}}
    return {'show': show, 'initialization': {'text_defaults': [
        {'vp': 4100, 'length_bytes': 2, 'ascii_preview': '28', 'control_offsets': [0x4020]}]}}


def test_joins_text_previews_and_classifies_widgets_by_page():
    out = dgus_pages.page_inventory(catalog())
    page = out['pages'][0]
    assert page['widgets'] == {'variable icon': 1, 'text': 1, 'numeric data': 1, 'unknown(9)': 1}
    assert page['backgrounds'] == [{'vp': 6553, 'offset': 0x4000, 'icon_bounds': [9, 9]}]
    assert page['texts'] == [{'vp': 4100, 'offset': 0x4020, 'box': [19, 122, 415, 178],
                              'text_length_bytes': 2, 'ascii_preview': '28'}]
    assert page['numerics'] == [{'vp': 4399, 'offset': 0x4040, 'origin': [189, 216],
                                 'color_rgb565': 65535, 'font_id': 0, 'font_x_dots': 32}]
    assert page['unclassified'] == [{'type': 'unknown(9)', 'vp': 1, 'offset': 0x4060}]
    assert out['type_totals'] == {'variable icon': 1, 'text': 1, 'numeric data': 1, 'unknown(9)': 1}


def test_text_without_joined_default_has_null_preview():
    data = catalog()
    data['initialization']['text_defaults'] = []
    out = dgus_pages.page_inventory(data)
    assert out['pages'][0]['texts'][0]['ascii_preview'] is None


def test_string_keyed_type_names_resolve():
    data = catalog()
    data['show']['known_type_names'] = {'17': 'text'}
    out = dgus_pages.page_inventory(data)
    assert out['pages'][0]['widgets']['text'] == 1

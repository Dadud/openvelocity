from openvelocity import dgus_bindings


def test_icon_requirements_keep_raw_endpoints_and_do_not_equate_sparse_with_missing():
    cat = {'pages': [{'index': 7, 'controls': [
        {'offset': 0x4000, 'type': 0, 'details': {'icon_library': 23, 'icon_bounds': [9, 5]}},
        {'offset': 0x4020, 'type': 2, 'details': {'icon_library': 23, 'icon_id': 6}},
        {'offset': 0x4040, 'type': 5, 'details': {'icon_library': 16, 'icon_id': 11}},
        {'offset': 0x4060, 'type': 4, 'details': {'picture_library': 0, 'picture_bounds': [0, 1]}},
    ]}]}
    result = dgus_bindings.audit_icons(cat, {23: {'slot_count': 10, 'entries': [{'id': 5}, {'id': 9}]}})
    assert [(x['page'], x['offset'], x['status'], x['endpoints_raw'], x.get('populated_count'))
            for x in result] == [(7, 0x4000, 'sparse-range', [9, 5], 2),
                                 (7, 0x4020, 'empty-slot', [6, 6], 0),
                                 (7, 0x4040, 'no-library', [11, 11], None)]

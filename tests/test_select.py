from dicomselect.database import Database


import pytest


def test_select():
    db = Database('tests/output/test.db')
    vals = ['75', '80', '97', '100']
    col = 'PercentSampling'

    with db as query:
        def assert_query(operator, values, expected):
            a = query.where(col, operator, values)
            assert a.count == expected
            a = query.where(col, operator, values, invert=True)
            assert a.count == 111 - expected

        with pytest.raises(ValueError):
            assert_query('invalid', vals, 0)
        with pytest.raises(ValueError):
            query.where('invalid-col', '=', vals)

        assert_query('=', vals[0], 11)
        assert_query('=', vals, 111)
        assert_query('>', vals[0], 100)

        assert_query('reGeXp', vals[0], 11)
        assert_query('regexp', vals, 111)

        assert_query('LIKE', vals, 111)
        assert_query('Like', '%0%', 97)

        with pytest.raises(ValueError):
            assert_query('between', vals[0], 0)
        with pytest.raises(ValueError):
            assert_query('between', vals[:3], 0)
        assert_query('betWEEN', vals[:2], 17)
        assert_query('BETween', vals, 111)

        assert_query('in', vals[0], 11)
        assert_query('in', vals, 111)
        pass
    query = db.open()
    query.where('StudyDate', '=', '20110707')
    db.close()

from dicomselect.select import DatabaseSelecter, Row


def test_select():
    s = DatabaseSelecter('./output/test.db')

    def group_func(row: Row) -> str:
        return 'a'

    s.group_by(group_func)
    pass

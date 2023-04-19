from dicomselect.select import Select, Row


def test_select():
    s = Select('./output/test.db')

    def group_func(row: Row) -> str:
        return 'a'

    s.group_by(group_func)
    pass
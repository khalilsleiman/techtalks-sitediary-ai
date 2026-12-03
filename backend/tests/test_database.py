from sqlalchemy import text


def test_database_connection(test_engine):
    with test_engine.connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar_one()

        assert result == 1


def test_database_isolation(test_engine):
    with test_engine.connect() as connection:
        database_name = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        assert database_name == "sitediary_test"

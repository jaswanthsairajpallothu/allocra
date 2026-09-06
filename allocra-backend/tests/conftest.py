import pytest
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_engine_for_tests


@pytest.fixture()
def db_session():
    engine = get_engine_for_tests()
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()

from data_platform.metadata.seed import seed_registry
from data_platform.db import session_scope
from data_platform.config import get_settings
from data_platform.logging import configure_logging


def main() -> None:
    configure_logging(get_settings())
    with session_scope() as session:
        seed_registry(session)
    print("Seed complete.")


if __name__ == "__main__":
    main()

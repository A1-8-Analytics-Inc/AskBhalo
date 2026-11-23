"""Additive Increment 05 seed. Does not drop askbhalo or reseed IESO history."""

from data_platform.commercial.oeb import certify_oeb_products
from data_platform.db import session_scope
from data_platform.metadata.increment05_seed import seed_increment_05


def main() -> None:
    with session_scope() as session:
        seed_increment_05(session)
        cert = certify_oeb_products(session)
        session.flush()
        print("Increment 05 seed complete.")
        for slug, status in cert.items():
            print(f"  {slug}: {status}")


if __name__ == "__main__":
    main()

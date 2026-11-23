"""Additive Increment 03.4 seed against the development database. No truncates."""

from sqlalchemy import text

from data_platform.commercial.track_b1 import certify_track_b1_products
from data_platform.db import session_scope
from data_platform.metadata.increment034_seed import seed_increment_034


def main() -> None:
    with session_scope() as session:
        seed_increment_034(session)
        cert = certify_track_b1_products(session)
        print("certify", cert)
        print("migration", session.execute(text("SELECT version_num FROM alembic_version")).scalar())
        print(
            "tx table exists",
            session.execute(
                text(
                    "SELECT count(*) FROM information_schema.tables "
                    "WHERE table_schema='public' AND table_name='std_ieso_tx_limit_interface'"
                )
            ).scalar(),
        )
        print(
            "p28 mappings verified",
            session.execute(
                text(
                    "SELECT count(*) FROM can_source_field_mappings "
                    "WHERE source_dataset_identity='ieso:dir:TxLimitsOutage0to2Days' "
                    "AND verification_status='VERIFIED'"
                )
            ).scalar(),
        )


if __name__ == "__main__":
    main()

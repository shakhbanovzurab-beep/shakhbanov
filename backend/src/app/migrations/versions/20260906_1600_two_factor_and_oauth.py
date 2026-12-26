"""two factor and oauth

Второй фактор входа, резервные коды и привязки к сторонним сервисам.

Две таблицы, а не одна, потому что живут они по-разному. Секрет один на
аккаунт и читается на каждой проверке — отсюда первичный ключ по пользователю
и хранение шифртекстом: по секрету **вычисляется** код, хешировать его нельзя,
а утечка одной только базы иначе отдавала бы вместе с ней все вторые факторы.
Резервных кодов десяток, каждый одноразовый, и ищутся они по отпечатку —
отсюда своя таблица с уникальным индексом по нему.

`last_slot` хранит номер уже принятого тридцатисекундного окна. Без него
подсмотренный код действует все свои полминуты и годится для повторного
входа: перехват шести цифр перестаёт быть разовым.

Revision ID: 0022_two_factor
Revises: 0021_cabinet
Create Date: 2026-09-06 16:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022_two_factor_oauth"
down_revision: str | Sequence[str] | None = "0021_cabinet"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Секрет TOTP, резервные коды и привязки к сервисам."""
    op.create_table(
        "two_factor",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("secret", sa.String(length=255), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_slot", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_two_factor_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_two_factor")),
    )
    op.create_index(op.f("ix_two_factor_created_at"), "two_factor", ["created_at"])

    op.create_table(
        "backup_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_backup_codes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backup_codes")),
    )
    op.create_index(op.f("ix_backup_codes_created_at"), "backup_codes", ["created_at"])
    op.create_index(
        op.f("ix_backup_codes_code_hash"),
        "backup_codes",
        ["code_hash"],
        unique=True,
    )
    # Непогашенные коды читателя: их считает вкладка «Безопасность», а
    # погашенные со временем становятся большинством таблицы.
    op.create_index(
        "ix_backup_codes_user_open",
        "backup_codes",
        ["user_id"],
        postgresql_where=sa.text("used_at IS NULL"),
    )

    _oauth()


def _oauth() -> None:
    """Привязки аккаунта к профилям у сторонних сервисов."""
    op.create_table(
        "oauth_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=191), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_oauth_accounts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_oauth_accounts")),
        # Один профиль провайдера — один аккаунт сайта. Без этого один и тот же
        # Google открывал бы два разных аккаунта, и вход становился бы
        # неоднозначным.
        sa.UniqueConstraint("provider", "subject", name="uq_oauth_accounts_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_oauth_accounts_user_provider"),
    )
    op.create_index(op.f("ix_oauth_accounts_created_at"), "oauth_accounts", ["created_at"])
    op.create_index(op.f("ix_oauth_accounts_user_id"), "oauth_accounts", ["user_id"])


def downgrade() -> None:
    """Возврат к схеме без второго фактора и привязок."""
    op.drop_index(op.f("ix_oauth_accounts_user_id"), table_name="oauth_accounts")
    op.drop_index(op.f("ix_oauth_accounts_created_at"), table_name="oauth_accounts")
    op.drop_table("oauth_accounts")
    op.drop_index("ix_backup_codes_user_open", table_name="backup_codes")
    op.drop_index(op.f("ix_backup_codes_code_hash"), table_name="backup_codes")
    op.drop_index(op.f("ix_backup_codes_created_at"), table_name="backup_codes")
    op.drop_table("backup_codes")
    op.drop_index(op.f("ix_two_factor_created_at"), table_name="two_factor")
    op.drop_table("two_factor")

"""add trailer_key to movies

Revision ID: b7f3c2a1d9e4
Revises: 0cc8c6497698
Create Date: 2026-12-14

Adds a nullable YouTube trailer key to movies, filled lazily by the detail
fetch alongside runtime and keywords. Existing rows stay NULL until their
detail is (re)fetched.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b7f3c2a1d9e4"
down_revision: Union[str, Sequence[str], None] = "0cc8c6497698"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("movies", sa.Column("trailer_key", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("movies", "trailer_key")

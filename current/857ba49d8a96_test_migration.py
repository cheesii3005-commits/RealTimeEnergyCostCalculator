#Safe migration

#Revision ID: 857ba49d8a96
#Revises: 
#Create Date: 2025-08-24 19:37:34.173669

#Safe migration - schema updates without dropping tables

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision: str = '857ba49d8a96'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    #Upgrade schema safely, preserving existing data.
    
    # Example: Ensure providers.region_id is NOT NULL and fix FK
    op.alter_column('providers', 'region_id',
                    existing_type=sa.INTEGER(),
                    nullable=False)
    op.drop_constraint(op.f('providers_region_id_fkey'), 'providers', type_='foreignkey')
    op.create_foreign_key(None, 'providers', 'regions', ['region_id'], ['id'])

    # Example: Add new columns to regions safely
    op.add_column('regions', sa.Column('id', sa.Integer(), nullable=False))
    op.add_column('regions', sa.Column('name', sa.String(length=50), nullable=True))
    
    # Convert JSON/text columns safely without dropping data
    op.alter_column('regions', 'network_peak_hours',
                    existing_type=sa.TEXT(),
                    type_=postgresql.JSON(astext_type=sa.Text()),
                    existing_nullable=True)
    op.alter_column('regions', 'summer_months',
                    existing_type=sa.TEXT(),
                    type_=postgresql.JSON(astext_type=sa.Text()),
                    existing_nullable=True)
    op.alter_column('regions', 'loss_factor',
                    existing_type=sa.NUMERIC(precision=5, scale=4),
                    type_=sa.Float(),
                    existing_nullable=True)

    # Add unique constraint safely
    op.create_unique_constraint(None, 'regions', ['name'])

    # Update tariff_components schema
    op.add_column('tariff_components', sa.Column('rate', sa.Numeric(precision=12, scale=6), nullable=False))
    op.alter_column('tariff_components', 'name',
                    existing_type=sa.TEXT(),
                    type_=sa.String(),
                    existing_nullable=False)
    op.alter_column('tariff_components', 'charge_type',
                    existing_type=sa.VARCHAR(),
                    nullable=False)
    op.alter_column('tariff_components', 'unit',
                    existing_type=sa.TEXT(),
                    type_=sa.String(),
                    nullable=False)
    op.drop_constraint(op.f('tariff_components_category_id_fkey'), 'tariff_components', type_='foreignkey')
    op.drop_constraint(op.f('tariff_components_region_id_fkey'), 'tariff_components', type_='foreignkey')

    # Update tariff_plans schema
    op.add_column('tariff_plans', sa.Column('type', sa.String(), nullable=False))
    op.alter_column('tariff_plans', 'provider_id',
                    existing_type=sa.INTEGER(),
                    nullable=False)
    op.alter_column('tariff_plans', 'region_id',
                    existing_type=sa.INTEGER(),
                    nullable=False)
    op.drop_constraint(op.f('tariff_plans_region_id_fkey'), 'tariff_plans', type_='foreignkey')
    op.create_foreign_key(None, 'tariff_plans', 'regions', ['region_id'], ['id'])


def downgrade() -> None:
    #Downgrade schema safely without dropping data.
    
    # Revert tariff_plans changes
    op.drop_constraint(None, 'tariff_plans', type_='foreignkey')
    op.alter_column('tariff_plans', 'region_id',
                    existing_type=sa.INTEGER(),
                    nullable=True)
    op.alter_column('tariff_plans', 'provider_id',
                    existing_type=sa.INTEGER(),
                    nullable=True)
    op.drop_column('tariff_plans', 'type')

    # Revert tariff_components changes
    op.drop_column('tariff_components', 'rate')
    op.alter_column('tariff_components', 'unit',
                    existing_type=sa.String(),
                    type_=sa.TEXT(),
                    nullable=True)
    op.alter_column('tariff_components', 'charge_type',
                    existing_type=sa.VARCHAR(),
                    nullable=True)
    op.alter_column('tariff_components', 'name',
                    existing_type=sa.String(),
                    type_=sa.TEXT(),
                    existing_nullable=False)

    # Revert regions changes
    op.drop_constraint(None, 'regions', type_='unique')
    op.alter_column('regions', 'network_peak_hours',
                    existing_type=postgresql.JSON(astext_type=sa.Text()),
                    type_=sa.TEXT(),
                    existing_nullable=True)
    op.alter_column('regions', 'summer_months',
                    existing_type=postgresql.JSON(astext_type=sa.Text()),
                    type_=sa.TEXT(),
                    existing_nullable=True)
    op.alter_column('regions', 'loss_factor',
                    existing_type=sa.Float(),
                    type_=sa.NUMERIC(precision=5, scale=4),
                    existing_nullable=True)

    # Revert providers changes
    op.drop_constraint(None, 'providers', type_='foreignkey')
    op.alter_column('providers', 'region_id',
                    existing_type=sa.INTEGER(),
                    nullable=True)

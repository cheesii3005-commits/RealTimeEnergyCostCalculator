Real-Time Energy Data Management Database
Database Engine: PostgreSQL 14+
Schema Type: Normalized Relational Schema with JSONB for flexible tariff and regional data
Purpose: Designed for real-time electricity consumption analytics, dynamic tariff calculations, and billing generation.
Overview:
This database schema provides the backbone for a real-time energy management system. It supports:

Region-based tariff structures

Dynamic pricing with JSONB-based tariff definitions

Real-time energy readings from smart meters

Automated invoice generation and analytics

Monthly trend analysis (maximum demand)

The schema blends relational normalization (for data integrity) with JSONB fields (for flexibility in storing evolving tariff and time-based configurations).

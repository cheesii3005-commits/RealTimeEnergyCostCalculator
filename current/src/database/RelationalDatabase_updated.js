//building a relational database for an energy company
// requires sequelize, sequelize-erd, pg, pg-hstore to be installed with npm/yarn install

//sequelizing database:
const { Sequelize, DataTypes } = require('sequelize');

// Database configuration
// Docker configuration
const sequelize = new Sequelize('energy_database', 'postgres', 'postgres', {
  host: 'localhost',
  port: 5432,
  dialect: 'postgres',
  logging: console.log, // Enable logging to see SQL queries
  pool: {
    max: 5,
    min: 0,
    acquire: 30000,
    idle: 10000
  },
  define: {
    underscored: true, // This makes all timestamps and foreign keys snake_case
    timestamps: true,
    createdAt: 'created_at',
    updatedAt: 'updated_at'
  }
});

// Local configuration (commented out)
/*
const sequelize = new Sequelize('energy_database', 'user', 'password', {
  host: 'localhost',
  dialect: 'postgres',
});
*/

//Region
const Region = sequelize.define('Region', {
    region_name: DataTypes.STRING,
    loss_factor: DataTypes.DECIMAL(5,4),
});

// Users
const User = sequelize.define('User', {
    name: DataTypes.STRING,
    email: DataTypes.STRING,
    address: DataTypes.STRING,
});

//Meter
const Meter = sequelize.define('Meter', {
    meter_serial: DataTypes.STRING,
    install_date: DataTypes.DATE,
    location: DataTypes.STRING,
});

//Client/Customer 
const Client = sequelize.define('Client', {
    name: DataTypes.STRING,
});

// Energy Readings
const EnergyReading = sequelize.define('EnergyReading', {
    timestamp: DataTypes.DATE,
    kwh_consumed: DataTypes.DECIMAL(10,5),
});

//Calculation costs
const CalcCost = sequelize.define('CalcCost', {
    total_cost_consumption : DataTypes.DECIMAL(10,5),
});

//TariffPlan
const TariffPlan = sequelize.define('TariffPlan', {
    supplier: DataTypes.STRING,
    plan_name: DataTypes.STRING,
    start_date: DataTypes.DATE,
    end_date: DataTypes.DATE,
    currency: DataTypes.STRING,
});

//Tariff Component time block
const TimeBlock = sequelize.define('TimeBlock', {
    time_range_start: DataTypes.TIME,
    time_range_end: DataTypes.TIME,
    rate_per_kwh: DataTypes.DECIMAL(10,5),
    block_type: DataTypes.STRING,
});

//Standing Charges
const StandingCharge = sequelize.define('StandingCharge', {
    daily_charge: DataTypes.DECIMAL(10,5),
});

//Loss Factors
const LossFactor = sequelize.define('LossFactors', {
    region: DataTypes.STRING,
    loss_multiplier: DataTypes.DECIMAL(5,3),
});

//Invoice
const Invoice = sequelize.define('Invoice', {
    issue_date: DataTypes.DATE,
    due_date: DataTypes.DATE,
    total_cost: DataTypes.DECIMAL(10,2),
});

//Invoice breakdown
const InvoiceBreakdownItem = sequelize.define('InvoiceBreakdownItem', {
    kwh_used: DataTypes.DECIMAL(8,4),
    amount: DataTypes.DECIMAL(10,2),
});

//Metre Reading
const MetreReading = sequelize.define('MetreReading', {
    timestamp: DataTypes.DATE,
    kwh_used: DataTypes.DECIMAL(6,4),
});

//Tariff Component
const TariffComp = sequelize.define('TariffComp', {
    component_name: DataTypes.STRING,
    rate: DataTypes.DECIMAL,
    unit: DataTypes.STRING,
    time_cat: DataTypes.STRING,
    is_peak: DataTypes.BOOLEAN,
    loss_factor: DataTypes.DECIMAL(5,4),
});

// Define relationships FKs
Meter.belongsTo(User);
User.hasMany(Meter);

Client.belongsTo(Region);
Region.hasMany(Client);

EnergyReading.belongsTo(Meter);
Meter.hasMany(EnergyReading);

CalcCost.belongsTo(EnergyReading);
EnergyReading.hasOne(CalcCost);

TimeBlock.belongsTo(TariffPlan);
TariffPlan.hasMany(TimeBlock);

StandingCharge.belongsTo(TariffPlan);
TariffPlan.hasMany(StandingCharge);

LossFactor.belongsTo(TariffPlan);
TariffPlan.hasMany(LossFactor);

Invoice.belongsTo(Client);
Invoice.belongsTo(TariffPlan);

InvoiceBreakdownItem.belongsTo(Invoice);
InvoiceBreakdownItem.belongsTo(TariffComp);

MetreReading.belongsTo(Client);

// Test database connection first
async function initDatabase() {
  try {
    // Test the connection
    await sequelize.authenticate();
    console.log('Database connection has been established successfully.');

    // Sync all models
    console.log('Starting database sync...');
    await sequelize.sync({ force: true });
    console.log('Database sync completed successfully.');

    // Create test data
    console.log('Creating test data...');
    try {
      const user = await User.create({
        name: 'Jane',
        email: 'jane.f@outlook.com',
        address: '123 Address Lane',
      });
      console.log('User created:', user.toJSON());

      const meter = await Meter.create({
        meter_serial: 'MTR-001',
        location: 'Kew',
        UserId: user.id,
      });
      console.log('Meter created:', meter.toJSON());

      const reading = await EnergyReading.create({
        timestamp: new Date(),
        kwh_consumed: 4.123,
        MeterId: meter.id,
      });
      console.log('Energy reading created:', reading.toJSON());

      const cost = await CalcCost.create({
        total_cost_consumption: 1.50,
        EnergyReadingId: reading.id,
      });
      console.log('Cost created:', cost.toJSON());

      console.log("All test data created successfully.");
    } catch (testDataError) {
      console.error('Error creating test data:', testDataError);
      throw testDataError; // Re-throw to be caught by outer try-catch
    }
  } catch (error) {
    console.error('Error during database initialization:', error);
    // Log the full error details
    if (error.original) {
      console.error('Original error:', error.original);
    }
    process.exit(1); // Exit with error code
  }
}

// Initialize database
initDatabase();

// Docker instructions
/*
Install and Run Docker and npm install 
1. Run container: docker-compose up -d  
2. Run code to init tables: node RelationalDatabase_updated.js
3. Connect to db and run SQL commands: docker exec -it energy_db psql -U postgres -d energy_database

To remove container and tables: docker-compose down -v
*/ 
//building a relational database for an energy company
// requires sequelize, sequelize-erd, pg, pg-hstore to be installed with npm/yarn install

//sequelizing database:
const { Sequelize, DataTypes } = require('sequelize');

// Database configuration
const sequelize = new Sequelize('energy_database', 'postgres', 'postgres', {
  host: 'localhost',
  port: 5432,
  dialect: 'postgres',
  logging: false, // Set to console.log to see SQL queries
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

// Test the connection
async function testConnection() {
  try {
    await sequelize.authenticate();
    console.log('Connection has been established successfully.');
  } catch (error) {
    console.error('Unable to connect to the database:', error);
  }
}

//Region
const Region = sequelize.define('Region', {
  region_name: {
    type: DataTypes.STRING,
    field: 'region_name'
  },
  loss_factor: {
    type: DataTypes.DECIMAL(5,4),
    field: 'loss_factor'
  }
}, {
  tableName: 'regions',
  underscored: true
});

//Client/Customer 
const Client = sequelize.define('Client', {
  name: {
    type: DataTypes.STRING,
    field: 'name'
  }
}, {
  tableName: 'clients',
  underscored: true
});
Client.belongsTo(Region, { foreignKey: 'region_id' });

//TariffPlan
const TariffPlan = sequelize.define('TariffPlan', {
  plan_cat: {
    type: DataTypes.STRING,
    field: 'plan_cat'
  },
  start_date: {
    type: DataTypes.DATE,
    field: 'start_date'
  },
  end_date: {
    type: DataTypes.DATE,
    field: 'end_date'
  }
}, {
  tableName: 'tariff_plans',
  underscored: true
});

//Tariff Component
const TariffComp = sequelize.define('TariffComp', {
  component_name: {
    type: DataTypes.STRING,
    field: 'component_name'
  },
  rate: {
    type: DataTypes.DECIMAL,
    field: 'rate'
  },
  unit: {
    type: DataTypes.STRING,
    field: 'unit'
  },
  time_cat: {
    type: DataTypes.STRING,
    field: 'time_cat'
  },
  is_peak: {
    type: DataTypes.BOOLEAN,
    field: 'is_peak'
  },
  loss_factor: {
    type: DataTypes.DECIMAL(5,4),
    field: 'loss_factor'
  }
}, {
  tableName: 'tariff_comps',
  underscored: true
});
TariffComp.belongsTo(TariffPlan, { foreignKey: 'tariff_plan_id' });

//Invoice
const Invoice = sequelize.define('Invoice', {
  issue_date: {
    type: DataTypes.DATE,
    field: 'issue_date'
  },
  due_date: {
    type: DataTypes.DATE,
    field: 'due_date'
  },
  total_cost: {
    type: DataTypes.DECIMAL(10,2),
    field: 'total_cost'
  }
}, {
  tableName: 'invoices',
  underscored: true
});
Invoice.belongsTo(Client, { foreignKey: 'client_id' });
Invoice.belongsTo(TariffPlan, { foreignKey: 'tariff_plan_id' });

//Invoice breakdown
const InvoiceBreakdownItem = sequelize.define('InvoiceBreakdownItem', {
  kwh_used: {
    type: DataTypes.DECIMAL(8,4),
    field: 'kwh_used'
  },
  amount: {
    type: DataTypes.DECIMAL(10,2),
    field: 'amount'
  }
}, {
  tableName: 'invoice_breakdown_items',
  underscored: true
});
InvoiceBreakdownItem.belongsTo(Invoice, { foreignKey: 'invoice_id' });
InvoiceBreakdownItem.belongsTo(TariffComp, { foreignKey: 'tariff_comp_id' });

//Metre Reading
const MetreReading = sequelize.define('MetreReading', {
  timestamp: {
    type: DataTypes.DATE,
    field: 'timestamp'
  },
  kwh_used: {
    type: DataTypes.DECIMAL(6,4),
    field: 'kwh_used'
  }
}, {
  tableName: 'metre_readings',
  underscored: true
});
MetreReading.belongsTo(Client, { foreignKey: 'client_id' });

//Sync database
testConnection().then(() => {
  sequelize.sync({force: true}).then(() => {
    console.log("Database successfully created.");
  }).catch(err => {
    console.error('Error creating database:', err);
  });
});



// Install and Run Docker and npm install 
// 1 Run container: docker-compose up -d  
// 2 Run code to init tables: node RelationalDatabase.js
// 3 Connect to db and run SQL commands: docker exec -it energy_db psql -U postgres -d energy_database

// remove container and tables: docker-compose down -v
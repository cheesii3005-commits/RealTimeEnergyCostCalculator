// API utility functions for backend integration

const API_BASE_URL = 'http://localhost:8000'; // Adjust this to match your backend URL

// Generic API call function
async function apiCall(endpoint, options = {}) {
  const url = `${API_BASE_URL}${endpoint}`;
  const config = {
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    ...options,
  };

  try {
    const response = await fetch(url, config);
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
    }
    
    return await response.json();
  } catch (error) {
    console.error(`API call failed for ${endpoint}:`, error);
    throw error;
  }
}

// Validate tariff endpoint
export async function validateTariff(tariffData) {
  return apiCall('/validate', {
    method: 'POST',
    body: JSON.stringify(tariffData),
  });
}

// Calculate invoice endpoint
export async function calculateInvoice(customerId, tariffVersionId, startDate, endDate, force = false) {
  return apiCall('/calculate', {
    method: 'POST',
    body: JSON.stringify({
      customer_id: parseInt(customerId),
      tariff_version_id: parseInt(tariffVersionId),
      start: startDate,
      end: endDate,
      force: force,
    }),
  });
}

// Save tariff endpoint
export async function saveTariff(tariffData) {
  return apiCall('/upload-tariff', {
    method: 'POST',
    body: JSON.stringify(tariffData),
  });
}

// Get customer bills endpoint
export async function getCustomerBills(customerId, startDate, endDate, tariffVersionId) {
  const params = new URLSearchParams({
    start: startDate,
    end: endDate,
    tariff_version_id: tariffVersionId.toString(),
  });
  
  return apiCall(`/customers/${customerId}/bills?${params}`, {
    method: 'GET',
  });
}
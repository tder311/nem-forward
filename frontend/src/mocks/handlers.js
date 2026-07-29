/**
 * Mock data for frontend tests — shapes mirror the backend's forecast,
 * predispatch, optimise/dispatch and bid-bands endpoint responses.
 */

export const mockForecastPrices = {
  region: 'NSW1',
  data: [
    { interval_datetime: '2025-01-15T10:30:00', predicted_price: 85.5, p10: 60.0, p90: 120.0 },
    { interval_datetime: '2025-01-15T11:00:00', predicted_price: 90.2, p10: 65.0, p90: 130.0 },
  ],
  count: 2,
  horizon_intervals: 336,
  model_trained_at: '2025-01-14T02:00:00',
  message: 'Forecast for NSW1',
};

export const mockForecastStatus = {
  status: 'idle',
};

export const mockPredispatchPrices = {
  region: 'NSW1',
  data: [
    { interval_datetime: '2025-01-15T10:30:00', rrp: 82.0 },
    { interval_datetime: '2025-01-15T11:00:00', rrp: 88.0 },
  ],
  count: 2,
  run_datetime: '2025-01-15T10:00:00',
  message: 'Latest pre-dispatch price forecast for NSW1 (2 intervals)',
};

export const mockOptimiseDispatch = {
  region: 'NSW1',
  inputs: {
    power_mw: 100,
    energy_mwh: 200,
    duration_h: 2.0,
    eff_rt: 0.85,
    cycle_cost_per_mwh: 0,
    cyclic: true,
  },
  total_revenue: 12500.5,
  n_cycles: 1.25,
  solver_status: 'Optimal',
  schedule: [
    {
      interval_datetime: '2025-01-15T10:30:00',
      charge_mw: 0,
      discharge_mw: 100,
      soc_mwh: 100,
      net_mw: 100,
      price: 85.5,
      revenue: 4275,
    },
    {
      interval_datetime: '2025-01-15T11:00:00',
      charge_mw: 100,
      discharge_mw: 0,
      soc_mwh: 50,
      net_mw: -100,
      price: 20.0,
      revenue: -1000,
    },
  ],
  count: 2,
  message: 'Optimal dispatch for NSW1: $12,500 over 2 intervals',
};

export const mockBidBands = {
  region: 'NSW1',
  price_grid: [-1000, 0, 50, 100, 200, 300, 500, 1000, 5000, 15000],
  curves: [
    {
      interval_datetime: '2025-01-15T10:30:00',
      forecast_price: 85.5,
      discharge_tranches: [0, 0, 20, 30, 25, 15, 10, 0, 0, 0],
      charge_tranches: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    },
  ],
  n_lp_solves: 480,
  message: 'Bid bands for NSW1',
};

// Helper to create axios mock responses
export const createAxiosMockResponse = (data, status = 200) => ({
  data,
  status,
  statusText: 'OK',
  headers: {},
  config: {},
});

// Setup axios mocks for common scenarios
export const setupAxiosMocks = (axios) => {
  axios.get.mockImplementation((url) => {
    if (url.includes('/api/forecast/prices')) {
      return Promise.resolve(createAxiosMockResponse(mockForecastPrices));
    }
    if (url.includes('/api/forecast/status')) {
      return Promise.resolve(createAxiosMockResponse(mockForecastStatus));
    }
    if (url.includes('/api/predispatch/prices')) {
      return Promise.resolve(createAxiosMockResponse(mockPredispatchPrices));
    }
    if (url.includes('/api/optimise/dispatch')) {
      return Promise.resolve(createAxiosMockResponse(mockOptimiseDispatch));
    }
    if (url.includes('/api/bid-bands')) {
      return Promise.resolve(createAxiosMockResponse(mockBidBands));
    }
    return Promise.resolve(createAxiosMockResponse({ data: [] }));
  });
  axios.post.mockImplementation(() => Promise.resolve(createAxiosMockResponse({ status: 'accepted' })));
};

// Reset all mocks
export const resetAxiosMocks = (axios) => {
  axios.get.mockReset();
  axios.post.mockReset();
};

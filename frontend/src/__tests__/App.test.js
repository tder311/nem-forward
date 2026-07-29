import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import App from '../App';
import axios from 'axios';
import { setupAxiosMocks, resetAxiosMocks } from '../mocks/handlers';

beforeEach(() => {
  setupAxiosMocks(axios);
});

afterEach(() => {
  resetAxiosMocks(axios);
});

describe('App', () => {
  test('renders header with title', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/NEM Forward/i)).toBeInTheDocument();
    });
  });

  test('renders exactly three tabs', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Price Forecast' })).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: 'Dispatch' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Bid Bands' })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /Price Forecast|Dispatch|Bid Bands/ })).toHaveLength(3);
  });

  test('renders dark mode toggle with label', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('Dark')).toBeInTheDocument();
    });
  });

  test('toggles dark mode when clicked', async () => {
    render(<App />);

    await waitFor(() => {
      const appElement = document.querySelector('.app');
      expect(appElement).toHaveClass('dark');
    });

    const toggle = document.querySelector('.toggle-switch');
    fireEvent.click(toggle);

    await waitFor(() => {
      const appElement = document.querySelector('.app');
      expect(appElement).toHaveClass('light');
    });
  });

  test('defaults to the Price Forecast tab', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Price Forecast' })).toHaveClass('active');
    });
  });
});

describe('App tab switching', () => {
  test('switching to Dispatch mounts DispatchPage', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Price Forecast' })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Dispatch' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Run optimisation' })).toBeInTheDocument();
    });
  });

  test('switching to Bid Bands mounts BidBandsPage', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Price Forecast' })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Bid Bands' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Compute' })).toBeInTheDocument();
    });
  });

  test('switching back to Price Forecast mounts ForecastPage', async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Price Forecast' })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Dispatch' }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Run optimisation' })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Price Forecast' }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Retrain model' })).toBeInTheDocument();
    });
  });
});

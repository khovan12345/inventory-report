// Simple API client for communicating with the backend.
// The base URL can be overridden by defining VITE_API_URL in your .env file.

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export async function fetchInventory() {
  const res = await fetch(`${API_BASE}/api/inventory`);
  if (!res.ok) throw new Error(`Failed to fetch inventory: ${res.status}`);
  return await res.json();
}

export async function fetchSummary() {
  const res = await fetch(`${API_BASE}/api/summary`);
  if (!res.ok) throw new Error(`Failed to fetch summary: ${res.status}`);
  return await res.json();
}

export async function fetchReport() {
  const res = await fetch(`${API_BASE}/api/report`);
  if (!res.ok) throw new Error(`Failed to fetch report: ${res.status}`);
  return await res.text();
}
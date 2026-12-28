import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

// Development uses the Vite proxy. Deployments can override the API origin.
const API_BASE_URL = (import.meta.env.VITE_API_URL || "/api").replace(/\/+$/, "");

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 20000,
  withCredentials: false,
});

// Keep credentials scoped to this tab. A new login must not inherit an older ledger.
for (const key of ["access_token", "refresh_token", "user", "financeos_transactions_v1",
  "financeos_categories_v1", "financeos_sources_v1", "financeos_payment_methods_v1",
  "financeos_budgets_v1"]) localStorage.removeItem(key);

export function clearSession() {
  for (const key of ["access_token", "refresh_token", "user"]) sessionStorage.removeItem(key);
}

function publicAuth(url?: string) {
  return url === "/auth/login/" || url === "/auth/register/";
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = sessionStorage.getItem("access_token");
  if (token && !publicAuth(config.url)) {
    config.headers.Authorization = "Bearer " + token;
    (config as typeof config & { owner?: string }).owner = sessionStorage.getItem("user") ?? "";
  }
  return config;
});

let refreshing: Promise<string> | undefined;
async function rotate(refresh: string) {
  try {
    const { data } = await axios.post(API_BASE_URL + "/auth/refresh/", { refresh }, { timeout: 20000 });
    if (sessionStorage.getItem("refresh_token") !== refresh) throw new Error("Account changed");
    if (!data.access || !data.refresh) throw new Error("Invalid session response");
    sessionStorage.setItem("access_token", data.access);
    sessionStorage.setItem("refresh_token", data.refresh);
    return data.access as string;
  } catch (error) {
    if (sessionStorage.getItem("refresh_token") === refresh &&
        axios.isAxiosError(error) && [401, 403].includes(error.response?.status ?? 0)) {
      clearSession();
      window.location.replace("/sign-in");
    }
    throw error;
  } finally {
    refreshing = undefined;
  }
}

apiClient.interceptors.response.use(response => response, async (error: AxiosError) => {
  const req = error.config as (InternalAxiosRequestConfig & { _retry?: boolean; owner?: string }) | undefined;
  const refresh = sessionStorage.getItem("refresh_token");
  if (!req || req._retry || error.response?.status !== 401 || publicAuth(req.url) || !refresh) throw error;
  if (req.owner !== sessionStorage.getItem("user")) throw error;
  req._retry = true;
  const access = sessionStorage.getItem("access_token");
  if (req.headers.Authorization === "Bearer " + access) {
    refreshing ??= rotate(refresh);
    await refreshing;
  }
  return apiClient(req);
});

export default apiClient;

import axios, {
  AxiosError,
  AxiosInstance,
  InternalAxiosRequestConfig,
} from "axios";

const api: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
  timeout: 15000,
  withCredentials: true,
});

export type GetTokenFn = () => Promise<string | null>;

type RetryableRequestConfig = InternalAxiosRequestConfig & {
  _authRetry?: boolean;
};

let identityTokenProvider: GetTokenFn = async () => null;
let interceptorsInstalled = false;
let csrfToken: string | null = null;
let csrfTokenRequest: Promise<string> | null = null;
let sessionRenewal: Promise<void> | null = null;

async function getCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken;
  if (!csrfTokenRequest) {
    csrfTokenRequest = api
      .get<{ csrf_token: string }>("/auth/csrf")
      .then(({ data }) => {
        if (!data.csrf_token) throw new Error("The API did not provide a CSRF token.");
        csrfToken = data.csrf_token;
        return data.csrf_token;
      })
      .finally(() => {
        csrfTokenRequest = null;
      });
  }
  return csrfTokenRequest;
}

function isAuthEndpoint(url?: string): boolean {
  return ["/auth/session", "/auth/refresh", "/auth/logout"].some((path) =>
    url?.includes(path),
  );
}

async function renewSession(): Promise<void> {
  try {
    const { data } = await api.post<{ csrf_token: string }>("/auth/refresh");
    csrfToken = data.csrf_token;
    return;
  } catch (refreshError) {
    if (
      !axios.isAxiosError(refreshError) ||
      refreshError.response?.status !== 401 ||
      refreshError.response.data?.error !== "SESSION_REFRESH_REQUIRED"
    ) {
      throw refreshError;
    }

    const identityToken = await identityTokenProvider();
    if (!identityToken) throw refreshError;
    const { data } = await api.post<{ csrf_token: string }>(
      "/auth/session",
      undefined,
      {
        headers: { Authorization: `Bearer ${identityToken}` },
      },
    );
    csrfToken = data.csrf_token;
  }
}

export function setupInterceptors(getIdentityToken: GetTokenFn) {
  identityTokenProvider = getIdentityToken;
  if (interceptorsInstalled) return;
  interceptorsInstalled = true;

  api.interceptors.request.use(async (config) => {
    const method = config.method?.toUpperCase() ?? "GET";
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      config.headers["X-CSRF-Token"] = await getCsrfToken();
    }
    return config;
  });

  api.interceptors.response.use(
    (response) => response,
    async (error: AxiosError) => {
      const config = error.config as RetryableRequestConfig | undefined;
      if (
        error.response?.status !== 401 ||
        !config ||
        config._authRetry ||
        isAuthEndpoint(config.url)
      ) {
        return Promise.reject(error);
      }

      config._authRetry = true;
      if (!sessionRenewal) {
        sessionRenewal = renewSession().finally(() => {
          sessionRenewal = null;
        });
      }
      await sessionRenewal;

      return api.request(config);
    },
  );
}

export default api;

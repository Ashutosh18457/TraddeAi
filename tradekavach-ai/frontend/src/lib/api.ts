import {
  AuthResponse,
  BehaviourOverview,
  BrokerCapability,
  DashboardSummary,
  ExecutedTrade,
  JournalEntry,
  JournalListResponse,
  RiskAlertItem,
  RiskOverview,
  RiskRuleItem,
  CooldownStatus,
  OptionHealthResponse,
  GreeksResponse,
  PayoffResponse,
  OptionHistoryItem,
  GeneratedReportItem,
  FullGeneratedReport,
  ReportSchedulePrefs,
  UserProfile,
} from "./types";

export interface GlobalSecurityReport {
  mode: string;
  live_execution: boolean;
  security_id: string;
  company_name: string;
  symbol: string;
  exchange: string;
  country: string;
  currency: string;
  sector: string;
  isin: string | null;
  figi: string | null;
  listing_status: string;
  data_availability: string;
  current_price: number;
  market_view: "Bullish" | "Bearish" | "Neutral";
  prediction_horizon: string;
  bullish_probability: number;
  bearish_probability: number;
  neutral_probability: number;
  trend: string;
  volatility: string;
  risk_level: string;
  market_regime: string;
  volume_ratio: number;
  rsi: number;
  recommendation: string;
  risk_adjusted_score: number;
  ai_explanation: string[];
  trading_plan: {
    entry_zone: { low: number; high: number };
    stop_loss: number;
    target_1: number;
    target_2: number;
    risk_reward: number;
    expected_return_pct: number;
    downside_risk_pct: number;
    invalidating_conditions: string[];
  };
  generated_at: string;
}

export function resolveApiBase(): string {
  const raw =
    process.env.NEXT_PUBLIC_API_BASE_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000/api/v1";
  const trimmed = raw.replace(/\/+$/, "");
  return trimmed.endsWith("/api/v1") ? trimmed : `${trimmed}/api/v1`;
}

export const API_BASE = resolveApiBase();

const TOKEN_KEY = "tk_access_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  auth = true,
  timeoutMs = 60_000
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  const url = `${API_BASE}${path}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(url, {
      ...options,
      headers,
      signal: options.signal ?? controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(`Request to ${url} timed out after ${Math.round(timeoutMs / 1000)}s.`);
    }
    const origin = typeof window !== "undefined" ? window.location.origin : "frontend";
    throw new Error(
      `Network/CORS error reaching ${url} from ${origin}. Ensure FastAPI backend is running and CORS_ORIGINS includes ${origin}.`
    );
  } finally {
    clearTimeout(timer);
  }

  if (!res.ok) {
    let message = `Request failed (${res.status}) at ${path}`;
    try {
      const errData = await res.json();
      if (errData?.detail) message = String(errData.detail);
    } catch {
      // keep fallback message
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const api = {
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    preferred_language: "en" | "hi";
    accept_non_advisory_terms: boolean;
  }) =>
    request<AuthResponse>(
      "/auth/register",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  login: (payload: { email: string; password: string }) =>
    request<AuthResponse>(
      "/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  logout: () => request<{ message: string }>("/auth/logout", { method: "POST" }),

  me: () => request<UserProfile>("/auth/me"),

  requestPasswordReset: (email: string) =>
    request<{ message: string; dev_reset_token?: string }>(
      "/auth/password-reset/request",
      { method: "POST", body: JSON.stringify({ email }) },
      false
    ),

  confirmPasswordReset: (token: string, new_password: string) =>
    request<{ message: string }>(
      "/auth/password-reset/confirm",
      { method: "POST", body: JSON.stringify({ token, new_password }) },
      false
    ),

  loadDemoDataset: () =>
    request<{ is_demo_data: boolean; closed_trades_matched: number }>(
      "/analytics/demo-dataset",
      { method: "POST" }
    ),

  analyseMarket: (market: "INDIA" | "GLOBAL") =>
    request<{
      market: "INDIA" | "GLOBAL";
      mode: string;
      live_execution: boolean;
      market_meta: {
        market_region: string;
        exchange: string;
        timezone: string;
        currency: string;
        benchmark_symbol: string;
        data_source: string;
      };
      sync: {
        status: string;
        bars_inserted: number;
        total_region_bars: number;
        symbols_updated: string[];
        last_synced_at: string;
      };
      analytics: {
        total_trades: number;
        gross_pnl: number;
        total_charges: number;
        net_pnl: number;
        win_rate: number;
      };
      ml_outlook: {
        symbol: string;
        signal: string;
        probability_up: number;
        rf_probability_up: number;
        xgb_probability_up: number;
        market_regime: string;
        trend_direction: string;
        confidence_level: string;
        atr_fraction: number;
        oos_accuracy: number;
        price_forecast: {
          lookback_window: number;
          last_close: number;
          predicted_next_close: number;
          expected_move_pct: number;
          oos_mae: number;
        };
      };
      risk_and_behaviour: {
        risk_status: string;
        active_alerts: number;
      };
      market_structure: {
        advances: number;
        declines: number;
        advance_decline_ratio: number;
        advance_pct: number;
        breadth_regime: string;
        positive_sectors: number;
        negative_sectors: number;
        avg_universe_return_pct: number;
        flow_regime: string;
        oi_buildup: string;
        pcr: number | null;
        blended_probability_up: number;
        conviction_score: number;
      };
      stock_predictions: Array<{
        symbol: string;
        exchange: string;
        asset_class: string;
        currency: string;
        current_price: number;
        predicted_next_close: number;
        expected_move_pct: number;
        oos_mae: number;
        direction: "UP" | "DOWN";
        probability_up: number;
        reason: string;
      }>;
      up_stocks: Array<{
        symbol: string;
        exchange: string;
        asset_class: string;
        currency: string;
        current_price: number;
        predicted_next_close: number;
        expected_move_pct: number;
        oos_mae: number;
        direction: "UP" | "DOWN";
        probability_up: number;
        reason: string;
      }>;
      down_stocks: Array<{
        symbol: string;
        exchange: string;
        asset_class: string;
        currency: string;
        current_price: number;
        predicted_next_close: number;
        expected_move_pct: number;
        oos_mae: number;
        direction: "UP" | "DOWN";
        probability_up: number;
        reason: string;
      }>;
      decision: {
        mode: string;
        live_execution: boolean;
        instrument: string;
        recommendation: "BUY_PAPER" | "SELL_PAPER" | "NO_TRADE";
        direction: string;
        horizon: string;
        probability_up: number;
        confidence_calibration: string;
        entry_zone: { low: number; high: number };
        stop_loss: number;
        target: number;
        expected_risk_reward: number;
        suggested_position_units: number;
        market_regime: string;
        garch_volatility: { vol_regime: string; forecast_next_annualized_vol: number };
        hmm_regime: { current_regime: string };
        supporting_evidence: string[];
        risk_warnings: string[];
      };
      agent_traces: Array<{
        agent: string;
        status: string;
        timestamp: string;
        summary: Record<string, unknown>;
      }>;
      performance_intelligence: {
        accuracy: number;
        log_loss: number;
        brier_score: number;
        calibration_ece: number;
        oos_mae: number;
        garch_vol_regime: string;
        hmm_regime: string;
        accepted_strategies: number;
        rejected_strategies: number;
      };
      chart_series: Array<{ date: string; close: number }>;
      insights: string[];
      report_summary: {
        headline: string;
        generated_at: string;
        non_advisory_notice: string;
      };
    }>("/analyse", { method: "POST", body: JSON.stringify({ market }) }, true, 120_000),

  liveMarketTicks: (market: "INDIA" | "GLOBAL", signal?: AbortSignal) =>
    request<{
      market: "INDIA" | "GLOBAL";
      mode: string;
      tick_mode: string;
      timestamp: string;
      market_structure: {
        advances: number;
        declines: number;
        advance_decline_ratio: number;
        advance_pct: number;
        breadth_regime: string;
        positive_sectors: number;
        negative_sectors: number;
        avg_universe_return_pct: number;
        flow_regime: string;
        oi_buildup: string;
        pcr: number | null;
        blended_probability_up: number;
        conviction_score: number;
      };
      stock_predictions: Array<{
        symbol: string;
        exchange: string;
        asset_class: string;
        currency: string;
        current_price: number;
        predicted_next_close: number;
        expected_move_pct: number;
        oos_mae: number;
        direction: "UP" | "DOWN";
        probability_up: number;
        reason: string;
      }>;
      up_stocks: Array<{
        symbol: string;
        exchange: string;
        asset_class: string;
        currency: string;
        current_price: number;
        predicted_next_close: number;
        expected_move_pct: number;
        oos_mae: number;
        direction: "UP" | "DOWN";
        probability_up: number;
        reason: string;
      }>;
      down_stocks: Array<{
        symbol: string;
        exchange: string;
        asset_class: string;
        currency: string;
        current_price: number;
        predicted_next_close: number;
        expected_move_pct: number;
        oos_mae: number;
        direction: "UP" | "DOWN";
        probability_up: number;
        reason: string;
      }>;
    }>(`/analyse/live?market=${market}`, { method: "GET", signal }, true, 10_000),

  searchGlobalStocks: (params: { q?: string; horizon?: string; direction?: string; country?: string }) => {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    if (params.horizon) qs.set("horizon", params.horizon);
    if (params.direction) qs.set("direction", params.direction);
    if (params.country) qs.set("country", params.country);
    return request<{
      query: string;
      horizon: string;
      count: number;
      results: Array<GlobalSecurityReport>;
    }>(`/global/search?${qs.toString()}`);
  },

  scanGlobalOpportunities: (params: { filter?: string; horizon?: string }) => {
    const qs = new URLSearchParams();
    if (params.filter) qs.set("filter", params.filter);
    if (params.horizon) qs.set("horizon", params.horizon);
    return request<{
      mode: string;
      filter: string;
      horizon: string;
      count: number;
      opportunities: Array<GlobalSecurityReport>;
    }>(`/global/scanner?${qs.toString()}`);
  },

  listGlobalExchanges: () =>
    request<{
      count: number;
      exchanges: Array<{
        code: string;
        name: string;
        country: string;
        currency: string;
        coverage_level: string;
        data_freshness: string;
        feed_supported: boolean;
        registered_securities: number;
        active_securities: number;
        data_provider: string;
        integration_health: string;
      }>;
    }>("/global/exchanges"),

  listNewGlobalListings: () =>
    request<{
      count: number;
      events: Array<{
        event_id: string;
        event_type: string;
        security_id: string;
        action: string;
        source_provider: string;
        timestamp: string;
      }>;
    }>("/global/listings/new"),

  getMlDataStatus: (region?: "INDIA" | "GLOBAL") =>
    request<{
      region_filter: string | null;
      dataset_count: number;
      version_count: number;
      datasets: Array<{
        id: string;
        symbol: string;
        timeframe: string;
        source_name: string;
        source_type: string;
        market_region: string;
        exchange: string;
        timezone: string;
        currency: string;
        data_source: string;
      }>;
      latest_versions: Array<{
        id: string;
        version: string;
        row_count: number;
        last_timestamp: string;
      }>;
      market_bars_summary: Array<{
        market_region: string;
        symbol: string;
        bar_count: number;
        last_timestamp: string | null;
      }>;
    }>(region ? `/ml/data/status?region=${region}` : "/ml/data/status"),

  getDashboard: (isDemo: boolean) =>
    request<DashboardSummary>(`/analytics/dashboard?is_demo=${isDemo}`),

  getTrades: (isDemo: boolean) =>
    request<ExecutedTrade[]>(`/analytics/trades?is_demo=${isDemo}`),

  getBrokerCapabilities: () =>
    request<BrokerCapability[]>("/brokers/capabilities", {}, false),

  simulateBreakeven: (payload: {
    segment: "FNO_OPT" | "FNO_FUT" | "EQ_INTRADAY" | "EQ_DELIVERY";
    quantity: number;
    entry_price: number;
    expected_exit_price: number;
    trade_date?: string;
  }) =>
    request<{
      segment: string;
      rule_version: string;
      charge_source: string;
      turnover: number;
      gross_pnl: number;
      total_charges: number;
      net_pnl: number;
      breakeven_points: number;
      breakeven_exit_price: number;
      items: Array<{ charge_type: string; amount: number; source: string }>;
    }>("/analytics/simulate-breakeven", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteTradingData: () =>
    request<{ message: string }>("/privacy/trading-data", { method: "DELETE" }),

  getBehaviourOverview: (params: {
    isDemo: boolean;
    dateFrom?: string;
    dateTo?: string;
  }) => {
    const qs = new URLSearchParams({ is_demo: String(params.isDemo) });
    if (params.dateFrom) qs.set("date_from", params.dateFrom);
    if (params.dateTo) qs.set("date_to", params.dateTo);
    return request<BehaviourOverview>(`/behaviour/overview?${qs.toString()}`);
  },

  listJournal: (params?: { tag?: string; dateFrom?: string; dateTo?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.tag) qs.set("tag", params.tag);
    if (params?.dateFrom) qs.set("date_from", params.dateFrom);
    if (params?.dateTo) qs.set("date_to", params.dateTo);
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    return request<JournalListResponse>(`/journal?${qs.toString()}`);
  },

  createJournal: (payload: {
    executed_trade_id?: string | null;
    trade_date?: string;
    setup_name?: string;
    entry_reason?: string;
    exit_reason?: string;
    observations?: string;
    notes: string;
    rule_followed: boolean;
    tags: string[];
  }) =>
    request<JournalEntry>("/journal", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateJournal: (
    id: string,
    payload: {
      setup_name?: string;
      entry_reason?: string;
      exit_reason?: string;
      observations?: string;
      notes?: string;
      rule_followed?: boolean;
      tags?: string[];
    }
  ) =>
    request<JournalEntry>(`/journal/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteJournal: (id: string) =>
    request<{ message: string }>(`/journal/${id}`, { method: "DELETE" }),

  getRiskOverview: (params: { isDemo: boolean; openExposure?: number }) => {
    const qs = new URLSearchParams({ is_demo: String(params.isDemo) });
    if (params.openExposure !== undefined && params.openExposure > 0) {
      qs.set("estimated_open_exposure", String(params.openExposure));
    }
    return request<RiskOverview>(`/risk/overview?${qs.toString()}`);
  },

  listRiskRules: () => request<RiskRuleItem[]>("/risk/rules"),

  createRiskRule: (payload: {
    rule_name: string;
    max_daily_loss: number;
    max_trades_per_day: number;
    max_trades_per_hour: number;
    max_consecutive_losses: number;
    cooldown_minutes: number;
    max_position_value?: number | null;
  }) =>
    request<RiskRuleItem>("/risk/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateRiskRule: (id: string, payload: Partial<RiskRuleItem>) =>
    request<RiskRuleItem>(`/risk/rules/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteRiskRule: (id: string) =>
    request<{ message: string }>(`/risk/rules/${id}`, { method: "DELETE" }),

  listRiskAlerts: (isDemo: boolean) =>
    request<RiskAlertItem[]>(`/risk/alerts?is_demo=${isDemo}`),

  acknowledgeRiskAlert: (id: string) =>
    request<{ id: string; resolution_status: string }>(
      `/risk/alerts/${id}/acknowledge`,
      { method: "POST" }
    ),

  getCooldown: () => request<CooldownStatus>("/risk/cooldown"),

  startCooldown: (reason: string, duration_minutes: number) =>
    request<{ id: string; status: string }>("/risk/cooldown/start", {
      method: "POST",
      body: JSON.stringify({ reason, duration_minutes, acknowledged: true }),
    }),

  endCooldown: () =>
    request<{ message: string; is_active: boolean }>("/risk/cooldown/end", {
      method: "POST",
    }),

  getOptionsHealth: () => request<OptionHealthResponse>("/options/health"),

  calcGreeks: (payload: {
    underlying_symbol: string;
    spot: number;
    strike: number;
    option_type: string;
    volatility: number;
    risk_free_rate: number;
    dividend_yield: number;
    days_to_expiry: number;
  }) =>
    request<GreeksResponse>("/options/greeks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcThetaDecay: (payload: {
    underlying_symbol: string;
    spot: number;
    strike: number;
    option_type: string;
    days_to_expiry: number;
    volatility: number;
    risk_free_rate: number;
  }) =>
    request<{
      data_label: string;
      current_price: number;
      current_time_value: number;
      current_theta_per_day: number;
      decay_curve: Array<{
        days_remaining: number;
        theoretical_price: number;
        time_value: number;
        theta_per_day: number;
      }>;
      expiry_day_sensitivity: Array<{
        label: string;
        days_remaining: number;
        theoretical_price: number;
        time_value: number;
        theta_per_day: number;
      }>;
      expiry_comparison: Array<{
        days_to_expiry: number;
        theoretical_price: number;
        time_value: number;
        theta_per_day: number;
      }>;
      disclosure: string;
    }>("/options/theta-decay", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcImpliedVol: (payload: {
    underlying_symbol: string;
    market_price: number;
    spot: number;
    strike: number;
    option_type: string;
    days_to_expiry: number;
    risk_free_rate: number;
    save_snapshot: boolean;
  }) =>
    request<{
      implied_volatility: number;
      implied_volatility_pct: number;
      model_price_check: number;
      solver_method: string;
      iv_scenarios: Array<{ label: string; iv_pct: number; theoretical_price: number }>;
      historical_iv_metrics: {
        available: boolean;
        historical_samples: number;
        iv_rank: number | null;
        iv_percentile: number | null;
        note: string;
      };
    }>("/options/implied-volatility", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  calcPayoff: (payload: {
    underlying_symbol: string;
    current_spot: number;
    days_to_expiry: number;
    volatility: number;
    legs: Array<{
      option_type: string;
      side: string;
      strike: number;
      premium: number;
      quantity: number;
    }>;
  }) =>
    request<PayoffResponse>("/options/payoff", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listStrategies: () =>
    request<{
      strategies: Array<{
        code: string;
        name: string;
        outlook: string;
        risk_explanation: string;
      }>;
      educational_note: string;
    }>("/options/strategies"),

  simulateStrategy: (payload: {
    underlying_symbol: string;
    strategy_code: string;
    spot: number;
    step_width: number;
    quantity: number;
    days_to_expiry: number;
    volatility: number;
  }) =>
    request<
      PayoffResponse & {
        strategy: { code: string; name: string; outlook: string; risk_explanation: string };
        premium_source: string;
        legs: Array<{
          option_type: string;
          side: string;
          strike: number;
          premium: number;
          quantity: number;
        }>;
        educational_note: string;
      }
    >("/options/strategies/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runScenario: (payload: {
    underlying_symbol: string;
    spot: number;
    strike: number;
    option_type: string;
    days_to_expiry: number;
    volatility: number;
    risk_free_rate: number;
    custom_spot_shift_pct?: number;
    custom_iv_shift_pct?: number;
    custom_days_elapsed?: number;
    custom_rate_shift_pct?: number;
  }) =>
    request<{
      data_label: string;
      base_price: number;
      scenarios: Array<{
        scenario_name: string;
        spot: number;
        volatility_pct: number;
        days_to_expiry: number;
        theoretical_price: number;
        estimated_pnl_change: number;
        greeks: { delta: number; theta_per_day: number; vega_per_1pct: number };
      }>;
      disclosure: string;
    }>("/options/scenario", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listOptionsHistory: () => request<OptionHistoryItem[]>("/options/history"),

  saveOptionsHistory: (payload: {
    category: string;
    title: string;
    inputs: Record<string, unknown>;
    outputs: Record<string, unknown>;
    data_source: string;
  }) =>
    request<{ id: string }>("/options/history", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getReportsOverview: (isDemo: boolean) =>
    request<{
      is_demo_data: boolean;
      generated_reports_count: number;
      performance: FullGeneratedReport["performance"];
      charges: FullGeneratedReport["charges"];
      behaviour: FullGeneratedReport["behaviour"];
      risk: FullGeneratedReport["risk"];
      scorecard: FullGeneratedReport["scorecard"];
    }>(`/reports/overview?is_demo=${isDemo}`),

  generateReport: (payload: {
    report_type: "DAILY" | "WEEKLY" | "MONTHLY" | "CUSTOM";
    period_start?: string;
    period_end?: string;
    is_demo_data: boolean;
  }) =>
    request<FullGeneratedReport>("/reports/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listGeneratedReports: (isDemo: boolean) =>
    request<{ total: number; items: GeneratedReportItem[] }>(
      `/reports?is_demo=${isDemo}&limit=25`
    ),

  getGeneratedReport: (id: string) =>
    request<FullGeneratedReport>(`/reports/${id}`),

  deleteGeneratedReport: (id: string) =>
    request<{ message: string }>(`/reports/${id}`, { method: "DELETE" }),

  downloadGeneratedReport: async (id: string, format: "pdf" | "csv" | "xlsx") => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/reports/${id}/download?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Export (${format.toUpperCase()}) failed.`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `tradekavach_report_${id.slice(0, 8)}.${format}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  },

  getReportSchedule: () => request<ReportSchedulePrefs>("/reports/schedules"),

  updateReportSchedule: (payload: Partial<ReportSchedulePrefs>) =>
    request<ReportSchedulePrefs>("/reports/schedules", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  downloadPdfReport: async (isDemo: boolean) => {
    const token = getStoredToken();
    const res = await fetch(
      `${API_BASE}/reports/trueprofit/pdf?is_demo=${isDemo}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }
    );
    if (!res.ok) {
      throw new Error("Unable to generate PDF report.");
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = isDemo
      ? "tradekavach_demo_report.pdf"
      : "tradekavach_trueprofit_report.pdf";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  },
};

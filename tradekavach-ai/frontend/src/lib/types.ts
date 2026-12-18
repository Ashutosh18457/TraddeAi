export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
  preferred_language: "en" | "hi";
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: UserProfile;
}

export interface EquityPoint {
  index: number;
  symbol: string;
  exit_time: string;
  cumulative_gross: number;
  cumulative_net: number;
}

export interface DashboardSummary {
  is_demo_data: boolean;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate: number;
  gross_pnl: number;
  total_charges: number;
  net_pnl: number;
  charges_pct_of_gross: number | null;
  charges_breakdown: Record<string, number>;
  charge_sources: Record<string, number>;
  daily_series: Array<{
    date: string;
    trades_count: number;
    gross_pnl: number;
    total_charges: number;
    net_pnl: number;
  }>;
  equity_curve: EquityPoint[];
}

export interface ExecutedTrade {
  id: string;
  symbol: string;
  segment: string;
  broker_name: string;
  direction: string;
  quantity: number;
  entry_price: number;
  exit_price: number;
  entry_time: string;
  exit_time: string;
  holding_minutes: number;
  turnover: number;
  gross_pnl: number;
  total_charges: number;
  net_pnl: number;
  breakeven_points: number;
  charge_source: string;
  rule_version: string;
  is_demo_data: boolean;
}

export interface BrokerCapability {
  broker_name: string;
  display_name: string;
  supports_manual_upload: boolean;
  supports_official_api: boolean;
  api_configured: boolean;
  required_env_vars: string[];
  notes: string;
}

export interface BehaviourOverview {
  is_demo_data: boolean;
  date_from: string | null;
  date_to: string | null;
  total_trades_analyzed: number;
  overtrading: {
    status: string;
    total_trades: number;
    active_days: number;
    avg_trades_per_day: number;
    median_trades_per_day: number;
    max_trades_in_a_day: number;
    avg_trades_per_active_hour: number;
    avg_minutes_between_trades: number | null;
    frequency_trend: string;
    overtrading_days: Array<{
      date: string;
      trades_count: number;
      baseline_median: number;
      rule_limit: number;
      net_pnl: number;
    }>;
  };
  revenge_patterns: {
    status: string;
    flagged_events_count: number;
    avg_interval_after_loss_min: number | null;
    avg_interval_after_win_min: number | null;
    post_consecutive_loss_spikes: number;
    events: Array<{
      trade_id: string;
      symbol: string;
      trade_date: string;
      entry_time: string;
      label: string;
      previous_trade_net_pnl: number;
      interval_minutes: number;
      size_multiplier: number;
      consecutive_losses_before: number;
      current_trade_net_pnl: number;
    }>;
  };
  position_sizing: {
    status: string;
    avg_position_value: number;
    median_position_value: number;
    max_position_value: number;
    min_position_value: number;
    variation_cv: number;
    avg_size_after_win: number | null;
    avg_size_after_loss: number | null;
    post_loss_size_change_pct: number | null;
    unusual_spikes: Array<{
      trade_id: string;
      symbol: string;
      trade_date: string;
      position_value: number;
      median_position_value: number;
      ratio_to_median: number;
      net_pnl: number;
    }>;
  };
  win_loss: {
    status: string;
    methodology: string;
    total_trades: number;
    winning_trades: number;
    losing_trades: number;
    win_rate: number;
    avg_win: number;
    avg_loss: number;
    profit_factor: number | null;
    total_profit: number;
    total_loss: number;
    largest_win: number;
    largest_loss: number;
    max_consecutive_wins: number;
    max_consecutive_losses: number;
  };
  time_analysis: {
    status: string;
    hourly: TimeBucket[];
    daily: TimeBucket[];
    weekday: TimeBucket[];
    sessions: TimeBucket[];
  };
  discipline_score: {
    score: number | null;
    confidence: string;
    data_completeness_pct: number;
    methodology: string;
    disclaimer: string;
    components: Array<{ name: string; score: number; max_score: number }>;
    supporting_evidence: string[];
    observations: string[];
  };
  ai_explanations: {
    source: string;
    explanations: string[];
  };
}

export interface TimeBucket {
  bucket: string;
  trades: number;
  wins: number;
  win_rate: number;
  gross_pnl: number;
  charges: number;
  net_pnl: number;
}

export interface JournalEntry {
  id: string;
  executed_trade_id: string | null;
  trade_symbol: string | null;
  trade_date: string;
  setup_name: string | null;
  entry_reason: string | null;
  exit_reason: string | null;
  observations: string | null;
  notes: string;
  rule_followed: boolean;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface JournalListResponse {
  total: number;
  limit: number;
  offset: number;
  items: JournalEntry[];
}

export interface RiskRuleItem {
  id: string;
  rule_name: string;
  is_enabled: boolean;
  max_daily_loss: number;
  max_trades_per_day: number;
  max_trades_per_hour: number;
  max_consecutive_losses: number;
  cooldown_minutes: number;
  max_position_value: number | null;
  max_position_qty: number | null;
  max_total_exposure: number | null;
  manual_pause_active: boolean;
  email_alerts_enabled: boolean;
  updated_at: string;
}

export interface RiskAlertItem {
  id: string;
  triggered_rule: string;
  actual_value: string;
  configured_threshold: string;
  severity: "INFO" | "WARNING" | "CRITICAL";
  resolution_status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  supporting_trade_refs: string[];
  message: string;
  is_demo_data: boolean;
  triggered_at: string;
  acknowledged_at: string | null;
}

export interface CooldownStatus {
  is_active: boolean;
  manual_pause_active: boolean;
  remaining_seconds: number;
  expired: boolean;
  active_session?: {
    id: string;
    reason: string;
    duration_minutes: number;
    started_at: string;
    expires_at: string;
  } | null;
  history?: Array<{
    id: string;
    reason: string;
    duration_minutes: number;
    status: string;
    started_at: string;
    ended_at: string | null;
  }>;
}

export interface RiskOverview {
  is_demo_data: boolean;
  monitoring_notice: string;
  active_rule: RiskRuleItem;
  open_alerts_count: number;
  new_alerts_created: number;
  overall_status: string;
  cooldown: CooldownStatus;
  daily_loss: {
    status: string;
    latest_date: string | null;
    daily_realized_net_pnl: number;
    estimated_open_exposure: number;
    remaining_loss_allowance: number;
    loss_limit_used_pct: number;
    violations_count: number;
  };
  loss_streak: {
    status: string;
    current_loss_streak: number;
    max_loss_streak: number;
    threshold: number;
    cooldown_recommended: boolean;
    cooldown_minutes: number;
  };
  position_limits: {
    status: string;
    max_observed_position_value: number;
    max_observed_qty: number;
    max_daily_exposure: number;
    median_position_value: number;
    violations: Array<{ symbol: string; date: string; type: string; observed: number; limit: number }>;
  };
  trade_frequency: {
    status: string;
    max_trades_day_observed: number;
    max_trades_hour_observed: number;
    rapid_post_loss_count: number;
  };
  adherence_trends: Array<{
    date: string;
    realized_net_pnl: number;
    remaining_allowance: number;
    trades_count: number;
    rules_breached: number;
    status: string;
  }>;
}

export interface OptionHealthResponse {
  status: string;
  module: string;
  model: string;
  manual_mode_ready: boolean;
  live_feed_configured: boolean;
  providers: Array<{
    provider_id: string;
    display_name: string;
    data_mode: string;
    configured: boolean;
    required_env_vars: string[];
    notes: string;
  }>;
}

export interface GreeksResponse {
  underlying_symbol: string;
  data_source: string;
  data_label: string;
  theoretical_price: number;
  intrinsic_value: number;
  time_value: number;
  at_expiry_edge_case: boolean;
  model: string;
  greeks: {
    delta: number;
    gamma: number;
    theta_annual: number;
    theta_per_day: number;
    vega_per_1pct: number;
    rho_per_1pct: number;
  };
  assumptions: string[];
}

export interface PayoffCurvePoint {
  spot: number;
  expiry_pnl: number;
  theoretical_current_pnl: number | null;
}

export interface PayoffResponse {
  net_premium: number;
  premium_type: string;
  max_profit: number | string;
  max_loss: number | string;
  breakeven_points: number[];
  risk_reward_ratio: number | null;
  payoff_curve: PayoffCurvePoint[];
  disclosure: string;
}

export interface OptionHistoryItem {
  id: string;
  category: string;
  title: string;
  inputs: Record<string, unknown>;
  outputs: Record<string, unknown>;
  model_version: string;
  data_source: string;
  created_at: string;
}

export interface GeneratedReportItem {
  id: string;
  report_type: "DAILY" | "WEEKLY" | "MONTHLY" | "CUSTOM";
  period_start: string;
  period_end: string;
  is_demo_data: boolean;
  status: string;
  calculation_version: string;
  ai_provider: string;
  ai_model: string | null;
  net_pnl: number;
  total_trades: number;
  overall_score: number | null;
  created_at: string;
}

export interface FullGeneratedReport {
  id: string;
  report_type: string;
  period_start: string;
  period_end: string;
  is_demo_data: boolean;
  performance: {
    status: string;
    total_trades: number;
    gross_pnl: number;
    total_charges: number;
    net_pnl: number;
    unrealized_pnl: number | null;
    unrealized_pnl_note: string;
    win_rate: number;
    daily_breakdown: Array<{ date: string; trades: number; win_rate: number; net_pnl: number }>;
    instrument_performance: Array<{ symbol: string; trades: number; net_pnl: number }>;
  };
  charges: {
    total_charges: number;
    charges_pct_of_gross: number | null;
    itemized: Record<string, number>;
    provenance: Record<string, number>;
  };
  behaviour: {
    overtrading_days: number;
    revenge_events_count: number;
    discipline_score: number | null;
  };
  risk: {
    overall_status: string;
    daily_loss_violations: number;
    open_alerts_count: number;
    cooldown_sessions_count: number;
  };
  options: {
    status: string;
    options_trades_count: number;
    options_net_pnl: number | null;
    observations: string[];
  };
  comparison?: {
    available: boolean;
    comparison_type: string;
    net_pnl_change?: number;
    note?: string;
  } | null;
  scorecard: {
    overall_score: number | null;
    confidence: string;
    methodology: string;
    disclaimer: string;
    components: Array<{ name: string; score: number; max_score: number }>;
    reason?: string | null;
  };
  ai_insights: {
    provider: string;
    model_name: string | null;
    insights: Array<{
      category: string;
      headline: string;
      narrative: string;
      evidence: Record<string, unknown>;
    }>;
  };
}

export interface ReportSchedulePrefs {
  daily_enabled: boolean;
  weekly_enabled: boolean;
  monthly_enabled: boolean;
  timezone: string;
  email_delivery_consented: boolean;
}

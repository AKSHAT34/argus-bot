"""
RL Position Sizer — PPO-based position sizing.
Learns optimal capital allocation per trade from historical outcomes.

State: features + portfolio state
Action: fraction of capital to allocate (0-10%)
Reward: risk-adjusted return

Falls back to rule-based sizing if not trained.
"""
import logging
import os
import numpy as np
from typing import Dict, Optional

logger = logging.getLogger("ml.rl_sizer")

MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "models", "rl_sizer.zip")

try:
    import gymnasium as gym
    from gymnasium import spaces
    from stable_baselines3 import PPO
    RL_AVAILABLE = True
except ImportError:
    RL_AVAILABLE = False
    logger.info("stable-baselines3/gymnasium not available — RL sizer disabled")


if RL_AVAILABLE:
    class ArgusTradeEnv(gym.Env):
        """Custom Gym environment for position sizing."""

        def __init__(self, trade_history: list = None):
            super().__init__()
            self.trade_history = trade_history or []
            self.current_idx = 0

            # State: 20 key features + 4 portfolio features
            self.observation_space = spaces.Box(low=-10, high=10, shape=(24,), dtype=np.float32)
            # Action: fraction of capital to allocate (0 to 0.10)
            self.action_space = spaces.Box(low=0, high=0.10, shape=(1,), dtype=np.float32)

        def _get_obs(self):
            if self.current_idx >= len(self.trade_history):
                return np.zeros(24, dtype=np.float32)

            trade = self.trade_history[self.current_idx]
            features = trade.get("features", {})

            obs = np.array([
                features.get("t_rsi", 50) / 100,
                features.get("t_macd_signal", 0),
                features.get("t_ema_signal", 0),
                features.get("t_supertrend_signal", 0),
                features.get("t_bb_position", 50) / 100,
                features.get("t_adx", 20) / 100,
                features.get("t_atr_signal", 0) / 10,
                features.get("t_stoch_signal", 0),
                features.get("t_volume_ratio", 1),
                features.get("t_vwap_signal", 0),
                features.get("sentiment_score", 0),
                features.get("m_vix_level", 0.5),
                features.get("w_rsi", 50) / 100 if "w_rsi" in features else 0.5,
                features.get("w_trend", 0),
                features.get("mtf_alignment", 0),
                features.get("f_momentum_score", 0),
                features.get("f_quality_score", 0),
                features.get("f_value_score", 0),
                features.get("corr_diversification", 1),
                features.get("d_52w_proximity", 0),
                # Portfolio state
                trade.get("cash_pct", 1.0),
                trade.get("n_open", 0) / 20,
                trade.get("regime_flag", 0),
                trade.get("rolling_pnl", 0) / 10,
            ], dtype=np.float32)

            return np.clip(obs, -10, 10)

        def reset(self, seed=None, options=None):
            super().reset(seed=seed)
            self.current_idx = 0
            return self._get_obs(), {}

        def step(self, action):
            allocation = float(action[0])
            trade = self.trade_history[self.current_idx] if self.current_idx < len(self.trade_history) else {}

            outcome_pct = trade.get("outcome_pct", 0) / 100
            # Reward: PnL scaled by allocation, penalize drawdown
            pnl = outcome_pct * allocation * 100
            drawdown_penalty = max(0, -outcome_pct) * allocation * 50
            # Sharpe-like bonus for consistent small gains
            sharpe_bonus = 0.1 if outcome_pct > 0 else 0
            reward = pnl + sharpe_bonus - drawdown_penalty

            self.current_idx += 1
            terminated = self.current_idx >= len(self.trade_history)
            truncated = False

            return self._get_obs(), reward, terminated, truncated, {}


class RLPositionSizer:
    """PPO-based position sizer with rule-based fallback."""

    def __init__(self):
        self.model = None
        self.trained = False
        self._load_model()

    def _load_model(self):
        """Load saved PPO model if exists."""
        if not RL_AVAILABLE:
            return
        try:
            if os.path.exists(MODEL_PATH):
                self.model = PPO.load(MODEL_PATH)
                self.trained = True
                logger.info("RL sizer loaded from %s", MODEL_PATH)
        except Exception as e:
            logger.warning("RL sizer load failed: %s", e)

    def get_allocation(self, features: Dict, portfolio_state: Dict) -> float:
        """
        Get recommended capital allocation fraction.

        Returns:
            Float 0.0-0.10 (fraction of capital to allocate).
            Falls back to rule-based if RL not trained.
        """
        if not RL_AVAILABLE or not self.trained or self.model is None:
            return self._rule_based_allocation(features, portfolio_state)

        try:
            obs = self._build_observation(features, portfolio_state)
            action, _ = self.model.predict(obs, deterministic=True)
            allocation = float(np.clip(action[0], 0, 0.10))
            logger.debug("RL sizer: %.2f%% allocation", allocation * 100)
            return allocation
        except Exception as e:
            logger.debug("RL prediction error: %s", e)
            return self._rule_based_allocation(features, portfolio_state)

    def _build_observation(self, features: Dict, portfolio_state: Dict) -> np.ndarray:
        """Build observation vector from features and portfolio state."""
        obs = np.array([
            features.get("t_rsi", 50) / 100,
            features.get("t_macd_signal", 0),
            features.get("t_ema_signal", 0),
            features.get("t_supertrend_signal", 0),
            features.get("t_bb_position", 50) / 100,
            features.get("t_adx", 20) / 100,
            features.get("t_atr_signal", 0) / 10,
            features.get("t_stoch_signal", 0),
            features.get("t_volume_ratio", 1),
            features.get("t_vwap_signal", 0),
            features.get("sentiment_score", 0),
            features.get("m_vix_level", 0.5),
            features.get("w_rsi", 50) / 100 if "w_rsi" in features else 0.5,
            features.get("w_trend", 0),
            features.get("mtf_alignment", 0),
            features.get("f_momentum_score", 0),
            features.get("f_quality_score", 0),
            features.get("f_value_score", 0),
            features.get("corr_diversification", 1),
            features.get("d_52w_proximity", 0),
            portfolio_state.get("cash_pct", 1.0),
            portfolio_state.get("n_open", 0) / 20,
            portfolio_state.get("regime_flag", 0),
            portfolio_state.get("rolling_pnl", 0) / 10,
        ], dtype=np.float32)
        return np.clip(obs, -10, 10)

    def _rule_based_allocation(self, features: Dict, portfolio_state: Dict) -> float:
        """Fallback rule-based position sizing."""
        confidence = features.get("confidence_score", 0.5)
        if confidence > 0.50:
            return 0.08  # High confidence: 8%
        elif confidence > 0.35:
            return 0.05  # Medium: 5%
        else:
            return 0.03  # Low: 3%

    def train(self, trade_history: list, total_timesteps: int = 10000):
        """Train PPO on historical trade data."""
        if not RL_AVAILABLE:
            logger.warning("Cannot train RL — stable-baselines3 not available")
            return

        if len(trade_history) < 30:
            logger.warning("Not enough trades for RL training (%d, need 30+)", len(trade_history))
            return

        logger.info("Training RL sizer on %d trades", len(trade_history))
        env = ArgusTradeEnv(trade_history)
        self.model = PPO("MlpPolicy", env, verbose=0, learning_rate=3e-4)
        self.model.learn(total_timesteps=total_timesteps)

        os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
        self.model.save(MODEL_PATH)
        self.trained = True
        logger.info("RL sizer trained and saved")


# Global singleton
rl_sizer = RLPositionSizer()

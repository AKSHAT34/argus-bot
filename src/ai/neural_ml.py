"""
Neural Network ML Model for Stock Prediction
Uses PyTorch for training on historical signal patterns and outcomes.
"""
import json
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple

# Try to import PyTorch, fall back to numpy-based network if not available
try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    print("[ML] PyTorch not found, using numpy-based neural network")


DATA_DIR = Path("data/ml_training")
MODEL_FILE = DATA_DIR / "neural_model.pth"
TRAINING_DATA_FILE = DATA_DIR / "training_data.json"


class NumpyNeuralNetwork:
    """Simple neural network using only numpy (fallback if PyTorch unavailable)."""
    
    def __init__(self, input_size=10, hidden_size=32, output_size=1):
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.output_size = output_size
        
        # Initialize weights with Xavier initialization
        self.w1 = np.random.randn(input_size, hidden_size) * np.sqrt(2.0 / input_size)
        self.b1 = np.zeros((1, hidden_size))
        self.w2 = np.random.randn(hidden_size, hidden_size) * np.sqrt(2.0 / hidden_size)
        self.b2 = np.zeros((1, hidden_size))
        self.w3 = np.random.randn(hidden_size, output_size) * np.sqrt(2.0 / hidden_size)
        self.b3 = np.zeros((1, output_size))
        
        self.learning_rate = 0.01
        
    def relu(self, x):
        return np.maximum(0, x)
    
    def sigmoid(self, x):
        return 1 / (1 + np.exp(-np.clip(x, -500, 500)))
    
    def forward(self, X):
        """Forward pass."""
        self.z1 = np.dot(X, self.w1) + self.b1
        self.a1 = self.relu(self.z1)
        self.z2 = np.dot(self.a1, self.w2) + self.b2
        self.a2 = self.relu(self.z2)
        self.z3 = np.dot(self.a2, self.w3) + self.b3
        self.output = self.sigmoid(self.z3)
        return self.output
    
    def predict(self, X):
        """Predict win probability."""
        return self.forward(X)
    
    def train(self, X, y, epochs=100):
        """Train the network with simple gradient descent."""
        losses = []
        
        for epoch in range(epochs):
            # Forward pass
            output = self.forward(X)
            
            # Calculate loss (binary cross-entropy)
            epsilon = 1e-15
            loss = -np.mean(y * np.log(output + epsilon) + (1 - y) * np.log(1 - output + epsilon))
            losses.append(loss)
            
            # Backward pass (simplified gradient descent)
            m = X.shape[0]
            
            # Output layer gradients
            dz3 = output - y
            dw3 = np.dot(self.a2.T, dz3) / m
            db3 = np.sum(dz3, axis=0, keepdims=True) / m
            
            # Hidden layer 2 gradients
            da2 = np.dot(dz3, self.w3.T)
            dz2 = da2 * (self.z2 > 0)
            dw2 = np.dot(self.a1.T, dz2) / m
            db2 = np.sum(dz2, axis=0, keepdims=True) / m
            
            # Hidden layer 1 gradients
            da1 = np.dot(dz2, self.w2.T)
            dz1 = da1 * (self.z1 > 0)
            dw1 = np.dot(X.T, dz1) / m
            db1 = np.sum(dz1, axis=0, keepdims=True) / m
            
            # Update weights
            self.w3 -= self.learning_rate * dw3
            self.b3 -= self.learning_rate * db3
            self.w2 -= self.learning_rate * dw2
            self.b2 -= self.learning_rate * db2
            self.w1 -= self.learning_rate * dw1
            self.b1 -= self.learning_rate * db1
        
        return losses[-1] if losses else 0
    
    def save(self, filepath):
        """Save model weights."""
        np.savez(filepath, 
                 w1=self.w1, b1=self.b1,
                 w2=self.w2, b2=self.b2,
                 w3=self.w3, b3=self.b3)
    
    def load(self, filepath):
        """Load model weights."""
        if Path(str(filepath) + '.npz').exists():
            data = np.load(str(filepath) + '.npz')
            self.w1, self.b1 = data['w1'], data['b1']
            self.w2, self.b2 = data['w2'], data['b2']
            self.w3, self.b3 = data['w3'], data['b3']
            return True
        return False


if TORCH_AVAILABLE:
    class TorchNeuralNetwork(nn.Module):
        """PyTorch neural network for prediction scoring."""
        
        def __init__(self, input_size=10, hidden_size=64):
            super().__init__()
            self.network = nn.Sequential(
                nn.Linear(input_size, hidden_size),
                nn.ReLU(),
                nn.Dropout(0.2),
                nn.Linear(hidden_size, hidden_size // 2),
                nn.ReLU(),
                nn.Dropout(0.2),
                nn.Linear(hidden_size // 2, 16),
                nn.ReLU(),
                nn.Linear(16, 1),
                nn.Sigmoid()
            )
        
        def forward(self, x):
            return self.network(x)


class NeuralMLPredictor:
    """
    Neural Network-based ML Predictor.
    Features:
    - Trains on historical signal patterns and outcomes
    - Predicts win probability for new signals
    - Continuously learns from new data
    """
    
    # Feature indices for input vector
    FEATURES = [
        'rsi',              # 0: RSI value (0-100)
        'macd',             # 1: MACD value (normalized)
        'bollinger_pos',    # 2: Bollinger position (0-100)
        'volume_ratio',     # 3: Volume ratio
        'trend_score',      # 4: Trend score (0-5)
        'volatility',       # 5: Volatility %
        'risk_reward',      # 6: Risk/Reward ratio
        'pattern_count',    # 7: Number of bullish patterns
        'confidence',       # 8: Original ML confidence
        'timeframe_days'    # 9: Investment timeframe in days
    ]
    
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.training_data = self._load_training_data()
        
        # Initialize model
        if TORCH_AVAILABLE:
            self.model = TorchNeuralNetwork(input_size=len(self.FEATURES))
            self.optimizer = optim.Adam(self.model.parameters(), lr=0.001)
            self.criterion = nn.BCELoss()
            self._load_model()
        else:
            self.model = NumpyNeuralNetwork(input_size=len(self.FEATURES))
            self.model.load(str(MODEL_FILE))
        
        self.training_history = []
    
    def _load_training_data(self) -> List[dict]:
        """Load historical training data."""
        if TRAINING_DATA_FILE.exists():
            with open(TRAINING_DATA_FILE, 'r') as f:
                return json.load(f)
        return []
    
    def _save_training_data(self):
        """Save training data."""
        with open(TRAINING_DATA_FILE, 'w') as f:
            json.dump(self.training_data[-5000:], f, indent=2)  # Keep last 5000
    
    def _load_model(self):
        """Load saved PyTorch model."""
        if TORCH_AVAILABLE and MODEL_FILE.exists():
            try:
                self.model.load_state_dict(torch.load(MODEL_FILE, weights_only=True))
                print("[Neural ML] Model loaded successfully")
            except Exception as e:
                print(f"[Neural ML] Could not load model: {e}")
    
    def _save_model(self):
        """Save PyTorch model."""
        if TORCH_AVAILABLE:
            torch.save(self.model.state_dict(), MODEL_FILE)
        else:
            self.model.save(str(MODEL_FILE))
    
    def extract_features(self, prediction: dict) -> np.ndarray:
        """Extract feature vector from prediction data."""
        indicators = prediction.get('indicators', {})
        
        features = [
            indicators.get('rsi', 50) / 100,  # Normalize RSI
            np.tanh(indicators.get('macd', 0)),  # Normalize MACD
            indicators.get('bollinger_position', 50) / 100,
            min(indicators.get('volume_ratio', 1), 5) / 5,  # Cap at 5x
            indicators.get('trend_score', 2.5) / 5,
            min(prediction.get('volatility_pct', 2), 10) / 10,
            min(prediction.get('risk_reward_ratio', 2), 10) / 10,
            len(prediction.get('chart_patterns', [])) / 5,
            prediction.get('ml_confidence', 50) / 100,
            min(prediction.get('estimated_days', 30), 180) / 180
        ]
        
        return np.array(features, dtype=np.float32)
    
    def predict_win_probability(self, prediction: dict) -> float:
        """Predict probability of winning trade."""
        features = self.extract_features(prediction).reshape(1, -1)
        
        if TORCH_AVAILABLE:
            self.model.eval()
            with torch.no_grad():
                x = torch.FloatTensor(features)
                prob = self.model(x).item()
        else:
            prob = self.model.predict(features)[0][0]
        
        return round(prob * 100, 1)  # Return as percentage
    
    def add_training_sample(self, prediction: dict, outcome: str):
        """Add a completed prediction to training data."""
        features = self.extract_features(prediction).tolist()
        label = 1.0 if outcome == 'win' else 0.0
        
        sample = {
            'features': features,
            'label': label,
            'ticker': prediction.get('ticker'),
            'date': datetime.now().isoformat(),
            'signals': prediction.get('signals', []),
            'return_pct': prediction.get('return_pct', 0)
        }
        
        self.training_data.append(sample)
        self._save_training_data()
        
        return sample
    
    def train_model(self, epochs: int = 100) -> dict:
        """Train the neural network on accumulated data."""
        if len(self.training_data) < 10:
            return {"status": "insufficient_data", "samples": len(self.training_data)}
        
        # Prepare data
        X = np.array([d['features'] for d in self.training_data], dtype=np.float32)
        y = np.array([[d['label']] for d in self.training_data], dtype=np.float32)
        
        if TORCH_AVAILABLE:
            X_tensor = torch.FloatTensor(X)
            y_tensor = torch.FloatTensor(y)
            
            self.model.train()
            
            final_loss = 0
            for epoch in range(epochs):
                self.optimizer.zero_grad()
                outputs = self.model(X_tensor)
                loss = self.criterion(outputs, y_tensor)
                loss.backward()
                self.optimizer.step()
                final_loss = loss.item()
                
                if epoch % 20 == 0:
                    print(f"[Neural ML] Epoch {epoch}, Loss: {final_loss:.4f}")
            
            self._save_model()
            
        else:
            final_loss = self.model.train(X, y, epochs=epochs)
            self.model.save(str(MODEL_FILE))
        
        # Calculate accuracy
        predictions = self.model.predict(X) if not TORCH_AVAILABLE else self.model(torch.FloatTensor(X)).detach().numpy()
        predicted_labels = (predictions > 0.5).astype(int)
        accuracy = (predicted_labels.flatten() == y.flatten()).mean() * 100
        
        result = {
            "status": "trained",
            "samples": len(self.training_data),
            "epochs": epochs,
            "final_loss": round(final_loss, 4),
            "accuracy": round(accuracy, 1),
            "timestamp": datetime.now().isoformat()
        }
        
        self.training_history.append(result)
        print(f"[Neural ML] Training complete: {accuracy:.1f}% accuracy on {len(self.training_data)} samples")
        
        return result
    
    def get_status(self) -> dict:
        """Get neural network status."""
        return {
            "model_type": "PyTorch" if TORCH_AVAILABLE else "Numpy",
            "training_samples": len(self.training_data),
            "features": self.FEATURES,
            "last_training": self.training_history[-1] if self.training_history else None,
            "model_file_exists": MODEL_FILE.exists()
        }


# Global instance
neural_predictor = NeuralMLPredictor()

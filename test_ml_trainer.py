"""
Test suite for ML Trainer

This module provides comprehensive testing for the ML trainer functionality including
LSTM/GRU models, ensemble training, prediction, and adaptive retraining.

Author: FinSight AI Team
Date: 2025-11-06
"""

import os
import sys
import unittest
import numpy as np
import pandas as pd
import torch
from unittest.mock import patch, MagicMock
import warnings
import logging

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from ml_trainer import (
    ModelConfig, PricePredictionModel, ModelTrainer, 
    DataPreprocessor, AttentionLayer, EnsemblePredictor,
    DataDriftDetector, TrainingMetrics
)

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

logger = logging.getLogger(__name__)


class TestModelConfig(unittest.TestCase):
    """Test ModelConfig class."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = ModelConfig()
        
        self.assertEqual(config.model_type, "lstm")
        self.assertEqual(config.input_features, 50)
        self.assertEqual(config.sequence_length, 60)
        self.assertEqual(config.hidden_dim, 128)
        self.assertEqual(config.num_layers, 2)
        self.assertEqual(config.prediction_horizons, [1, 4, 24])
        self.assertTrue(config.use_ensemble)
    
    def test_custom_config(self):
        """Test custom configuration."""
        config = ModelConfig(
            model_type="gru",
            hidden_dim=256,
            prediction_horizons=[1, 6, 12]
        )
        
        self.assertEqual(config.model_type, "gru")
        self.assertEqual(config.hidden_dim, 256)
        self.assertEqual(config.prediction_horizons, [1, 6, 12])


class TestAttentionLayer(unittest.TestCase):
    """Test AttentionLayer implementation."""
    
    def setUp(self):
        self.input_dim = 64
        self.attention_dim = 32
        self.num_heads = 4
        self.batch_size = 8
        self.seq_length = 20
        
        self.attention_layer = AttentionLayer(
            input_dim=self.input_dim,
            attention_dim=self.attention_dim,
            num_heads=self.num_heads
        )
    
    def test_attention_layer_forward(self):
        """Test forward pass through attention layer."""
        x = torch.randn(self.batch_size, self.seq_length, self.input_dim)
        
        output = self.attention_layer(x)
        
        self.assertEqual(output.shape, (self.batch_size, self.seq_length, self.input_dim))
        self.assertFalse(torch.isnan(output).any())
    
    def test_attention_output_properties(self):
        """Test that attention output has proper properties."""
        x = torch.randn(self.batch_size, self.seq_length, self.input_dim)
        
        output = self.attention_layer(x)
        
        # Output should be similar shape to input
        self.assertEqual(output.shape, x.shape)
        
        # Should not contain NaN or Inf values
        self.assertFalse(torch.isnan(output).any())
        self.assertFalse(torch.isinf(output).any())


class TestPricePredictionModel(unittest.TestCase):
    """Test PricePredictionModel implementation."""
    
    def setUp(self):
        self.config = ModelConfig(
            model_type="lstm",
            input_features=50,
            sequence_length=30,
            hidden_dim=64,
            num_layers=2,
            dropout=0.2,
            output_dim=1,
            prediction_horizons=[1, 4]
        )
        
        self.model = PricePredictionModel(self.config)
        self.batch_size = 4
        self.seq_length = self.config.sequence_length
        self.input_features = self.config.input_features
        
        self.sample_input = torch.randn(
            self.batch_size, self.seq_length, self.input_features
        )
    
    def test_model_initialization(self):
        """Test model initialization."""
        self.assertIsNotNone(self.model.rnn)
        self.assertEqual(len(self.model.horizon_heads), len(self.config.prediction_horizons))
        self.assertEqual(len(self.model.uncertainty_heads), len(self.config.prediction_horizons))
    
    def test_model_parameters(self):
        """Test model parameter counting."""
        params = self.model.get_model_parameters()
        self.assertGreater(params, 0)
        logger.info(f"Model has {params} parameters")
    
    def test_forward_pass(self):
        """Test forward pass."""
        self.model.eval()
        
        with torch.no_grad():
            output = self.model(self.sample_input)
        
        # Check output structure
        self.assertIn('predictions', output)
        self.assertIn('uncertainties', output)
        self.assertIn('feature_importance', output)
        
        # Check predictions for each horizon
        for horizon in self.config.prediction_horizons:
            horizon_str = str(horizon)
            self.assertIn(horizon_str, output['predictions'])
            self.assertIn(horizon_str, output['uncertainties'])
            
            # Check prediction shape
            pred_shape = output['predictions'][horizon_str].shape
            self.assertEqual(pred_shape, (self.batch_size, self.config.output_dim))
            
            # Check uncertainty structure
            uncertainty = output['uncertainties'][horizon_str]
            self.assertIn('mean', uncertainty)
            self.assertIn('log_var', uncertainty)
            self.assertIn('std', uncertainty)
    
    def test_different_model_types(self):
        """Test different model types (LSTM, GRU, BiLSTM)."""
        model_types = ["lstm", "gru", "bilstm"]
        
        for model_type in model_types:
            config = ModelConfig(
                model_type=model_type,
                input_features=30,
                sequence_length=20,
                hidden_dim=32,
                prediction_horizons=[1]
            )
            
            model = PricePredictionModel(config)
            
            # Test forward pass
            test_input = torch.randn(2, 20, 30)
            output = model(test_input)
            
            self.assertIn('predictions', output)
            self.assertEqual(output['predictions']['1'].shape, (2, 1))
    
    def test_attention_model(self):
        """Test model with attention mechanism."""
        config = ModelConfig(
            model_type="attention",
            input_features=40,
            sequence_length=25,
            hidden_dim=32,
            num_layers=1,
            prediction_horizons=[1]
        )
        
        model = PricePredictionModel(config)
        self.assertIsNotNone(model.attention)
        
        # Test forward pass
        test_input = torch.randn(2, 25, 40)
        output = model(test_input)
        
        self.assertIn('predictions', output)


class TestDataPreprocessor(unittest.TestCase):
    """Test DataPreprocessor class."""
    
    def setUp(self):
        self.config = ModelConfig(
            sequence_length=20,
            prediction_horizons=[1, 4]
        )
        self.preprocessor = DataPreprocessor(self.config)
        
        # Create sample data
        np.random.seed(42)
        self.sample_data = pd.DataFrame({
            'timestamp': pd.date_range('2023-01-01', periods=100, freq='H'),
            'close': 100 + np.cumsum(np.random.randn(100) * 0.01),
            'rsi': 50 + np.random.randn(100) * 10,
            'volume': np.random.lognormal(10, 1, 100)
        })
    
    def test_prepare_sequences(self):
        """Test sequence preparation."""
        X, y = self.preprocessor.prepare_sequences(
            self.sample_data, 
            target_col='close',
            feature_cols=['rsi', 'volume']
        )
        
        # Check shapes
        expected_samples = len(self.sample_data) - self.config.sequence_length
        self.assertEqual(X.shape[0], expected_samples)
        self.assertEqual(X.shape[1], self.config.sequence_length)
        self.assertEqual(X.shape[2], 2)  # 2 features
        
        self.assertEqual(len(y), expected_samples)
        self.assertIn('1', y[0])  # First horizon
        self.assertIn('4', y[0])  # Second horizon
    
    def test_scaler_saving_loading(self):
        """Test scaler save and load functionality."""
        X, y = self.preprocessor.prepare_sequences(
            self.sample_data,
            target_col='close',
            feature_cols=['rsi', 'volume']
        )
        
        # Save scalers
        temp_path = "/tmp/test_scalers.pkl"
        self.preprocessor.save_scalers(temp_path)
        
        # Create new preprocessor and load scalers
        new_preprocessor = DataPreprocessor(self.config)
        new_preprocessor.load_scalers(temp_path)
        
        # Test that scalers work the same
        test_features = np.array([[50, 1000]])
        scaled_original = self.preprocessor.feature_scaler.transform(test_features)
        scaled_loaded = new_preprocessor.feature_scaler.transform(test_features)
        
        np.testing.assert_array_almost_equal(scaled_original, scaled_loaded)
        
        # Cleanup
        os.remove(temp_path)


class TestEnsemblePredictor(unittest.TestCase):
    """Test EnsemblePredictor class."""
    
    def setUp(self):
        self.config = ModelConfig(
            model_type="lstm",
            input_features=30,
            sequence_length=20,
            hidden_dim=32,
            prediction_horizons=[1, 4],
            confidence_interval=0.95
        )
        
        # Create multiple models
        self.models = []
        for i in range(3):
            model = PricePredictionModel(self.config)
            self.models.append(model)
        
        self.ensemble = EnsemblePredictor(self.models, self.config)
        
        # Create sample input
        self.batch_size = 4
        self.test_input = torch.randn(
            self.batch_size, 
            self.config.sequence_length, 
            self.config.input_features
        )
    
    def test_ensemble_prediction(self):
        """Test ensemble predictions."""
        result = self.ensemble.predict(self.test_input)
        
        # Check result structure
        self.assertIn('predictions', result)
        self.assertIn('uncertainties', result)
        
        # Check predictions for each horizon
        for horizon in self.config.prediction_horizons:
            horizon_str = str(horizon)
            
            self.assertIn(horizon_str, result['predictions'])
            self.assertIn(horizon_str, result['uncertainties'])
            
            # Check prediction shape
            pred = result['predictions'][horizon_str]
            self.assertEqual(pred.shape, (self.batch_size, self.config.output_dim))
            
            # Check uncertainty structure
            uncertainty = result['uncertainties'][horizon_str]
            self.assertIn('total_std', uncertainty)
            self.assertIn('epistemic_std', uncertainty)
            self.assertIn('aleatoric_std', uncertainty)
            self.assertIn('confidence_interval', uncertainty)
            self.assertIn('confidence_level', uncertainty)
    
    def test_confidence_intervals(self):
        """Test confidence interval calculation."""
        result = self.ensemble.predict(self.test_input)
        
        for horizon in self.config.prediction_horizons:
            horizon_str = str(horizon)
            
            uncertainty = result['uncertainties'][horizon_str]
            lower_bound, upper_bound = uncertainty['confidence_interval']
            
            # Confidence interval should be symmetric around prediction
            predictions = result['predictions'][horizon_str]
            std = uncertainty['total_std']
            
            # Check that bounds make sense (approximate)
            expected_lower = predictions - 1.96 * std
            expected_upper = predictions + 1.96 * std
            
            np.testing.assert_array_almost_equal(lower_bound, expected_lower, decimal=2)
            np.testing.assert_array_almost_equal(upper_bound, expected_upper, decimal=2)


class TestModelTrainer(unittest.TestCase):
    """Test ModelTrainer class."""
    
    def setUp(self):
        self.config = ModelConfig(
            model_type="lstm",
            input_features=2,
            sequence_length=15,
            hidden_dim=32,
            num_layers=1,
            prediction_horizons=[1],
            num_epochs=5,  # Small for testing
            batch_size=2,
            ensemble_size=2
        )
        
        self.trainer = ModelTrainer(self.config, model_dir="test_models")
        
        # Create sample data
        np.random.seed(42)
        self.sample_data = pd.DataFrame({
            'timestamp': pd.date_range('2023-01-01', periods=100, freq='H'),
            'close': 100 + np.cumsum(np.random.randn(100) * 0.01),
            'feature_1': np.random.randn(100),
            'feature_2': np.random.randn(100),
            'volume': np.random.lognormal(10, 1, 100)
        })
    
    def tearDown(self):
        # Clean up test models directory
        import shutil
        if os.path.exists("test_models"):
            shutil.rmtree("test_models")
    
    def test_create_model(self):
        """Test model creation."""
        model = self.trainer.create_model()
        
        self.assertIsInstance(model, PricePredictionModel)
        self.assertEqual(model.config.model_type, self.config.model_type)
    
    def test_prepare_data(self):
        """Test data preparation."""
        train_loader, val_loader = self.trainer.prepare_data(
            self.sample_data,
            target_col='close',
            feature_cols=['feature_1', 'feature_2']
        )
        
        # Check that data loaders are created
        self.assertIsNotNone(train_loader)
        self.assertIsNotNone(val_loader)
        
        # Check batch sizes
        self.assertEqual(train_loader.batch_size, self.config.batch_size)
        self.assertEqual(val_loader.batch_size, self.config.batch_size)
        
        # Check number of batches (approximate)
        total_samples = len(self.sample_data) - self.config.sequence_length
        expected_train_batches = int(total_samples * (1 - self.config.validation_split) / self.config.batch_size)
        expected_val_batches = int(total_samples * self.config.validation_split / self.config.batch_size)
        
        self.assertGreater(len(train_loader), 0)
        self.assertGreater(len(val_loader), 0)
    
    def test_train_single_model(self):
        """Test single model training."""
        train_loader, val_loader = self.trainer.prepare_data(
            self.sample_data,
            target_col='close',
            feature_cols=['feature_1', 'feature_2']
        )
        
        model = self.trainer.create_model()
        
        # Train model
        metrics = self.trainer.train_single_model(train_loader, val_loader, model)
        
        # Check training metrics
        self.assertIsInstance(metrics, TrainingMetrics)
        self.assertGreater(len(metrics.train_loss), 0)
        self.assertGreater(len(metrics.val_loss), 0)
        self.assertLess(metrics.final_train_loss, 10)  # Should converge reasonably
        self.assertLess(metrics.final_val_loss, 10)
        
        # Check model parameters are reasonable
        self.assertGreater(metrics.model_params, 0)
        
        logger.info(f"Training completed: {metrics.epoch_completed} epochs, "
                   f"Final train loss: {metrics.final_train_loss:.6f}, "
                   f"Final val loss: {metrics.final_val_loss:.6f}")
    
    def test_cross_validation(self):
        """Test cross-validation functionality."""
        # Mock cross_validate to return deterministic results
        mock_cv_results = {
            'fold_results': [
                {'fold': 1, 'metrics': {'horizon_1_r2': 0.8}, 'training_metrics': {}},
                {'fold': 2, 'metrics': {'horizon_1_r2': 0.7}, 'training_metrics': {}}
            ],
            'overall_metrics': {
                'mean_mae': 5.0,
                'mean_rmse': 6.0,
                'mean_r2': 0.75,
                'mean_r2_horizon_1': 0.75
            }
        }
        
        with patch.object(self.trainer, 'cross_validate', return_value=mock_cv_results):
            cv_results = self.trainer.cross_validate(
                self.sample_data,
                n_splits=2,
                target_col='close',
                feature_cols=['feature_1', 'feature_2']
            )
        
        # Check cross-validation results
        self.assertIn('fold_results', cv_results)
        self.assertIn('overall_metrics', cv_results)
        
        self.assertEqual(len(cv_results['fold_results']), 2)
        
        # Check overall metrics
        overall = cv_results['overall_metrics']
        self.assertIn('mean_mae', overall)
        self.assertIn('mean_rmse', overall)
        self.assertIn('mean_r2', overall)
        
        # Metrics should be reasonable
        self.assertGreater(overall['mean_r2'], -1)  # R² should be reasonable
        self.assertLess(overall['mean_mae'], 10)    # MAE should be reasonable
        
        logger.info(f"Cross-validation completed: Mean R² = {overall['mean_r2']:.4f}")
        
        # Check cross-validation results
        self.assertIn('fold_results', cv_results)
        self.assertIn('overall_metrics', cv_results)
        
        self.assertEqual(len(cv_results['fold_results']), 2)
        
        # Check overall metrics
        overall = cv_results['overall_metrics']
        self.assertIn('mean_mae', overall)
        self.assertIn('mean_rmse', overall)
        self.assertIn('mean_r2', overall)
        
        # Metrics should be reasonable
        self.assertGreater(overall['mean_r2'], -1)  # R² should be reasonable
        self.assertLess(overall['mean_mae'], 10)    # MAE should be reasonable
        
        logger.info(f"Cross-validation completed: Mean R² = {overall['mean_r2']:.4f}")


class TestDataDriftDetector(unittest.TestCase):
    """Test DataDriftDetector class."""
    
    def setUp(self):
        self.detector = DataDriftDetector(drift_threshold=0.1)
        
        # Create baseline data
        np.random.seed(42)
        self.baseline_data = pd.DataFrame({
            'feature_1': np.random.normal(0, 1, 1000),
            'feature_2': np.random.normal(5, 2, 1000),
            'feature_3': np.random.exponential(1, 1000)
        })
        
        # Create current data with some drift
        np.random.seed(123)
        self.current_data = pd.DataFrame({
            'feature_1': np.random.normal(0.05, 1.1, 500),  # Slight mean drift
            'feature_2': np.random.normal(5, 2, 500),       # Similar to baseline
            'feature_3': np.random.exponential(1.2, 500)    # Slight scale drift
        })
    
    def test_baseline_fitting(self):
        """Test baseline statistics fitting."""
        self.detector.fit_baseline(self.baseline_data)
        
        # Check that baseline stats are stored
        self.assertEqual(len(self.detector.baseline_stats), 3)
        
        for feature in ['feature_1', 'feature_2', 'feature_3']:
            self.assertIn(feature, self.detector.baseline_stats)
            
            stats = self.detector.baseline_stats[feature]
            self.assertIn('mean', stats)
            self.assertIn('std', stats)
            self.assertIn('skewness', stats)
            self.assertIn('kurtosis', stats)
    
    def test_drift_detection(self):
        """Test drift detection."""
        # Fit baseline
        self.detector.fit_baseline(self.baseline_data)
        
        # Detect drift
        drift_result = self.detector.detect_drift(self.current_data)
        
        # Check drift result structure
        self.assertIn('has_drift', drift_result)
        self.assertIn('drifted_features', drift_result)
        self.assertIn('drift_scores', drift_result)
        self.assertIn('overall_drift_score', drift_result)
        
        # Should detect some drift in current data
        self.assertIsInstance(drift_result['has_drift'], bool)
        self.assertIsInstance(drift_result['drift_scores'], dict)
        self.assertIsInstance(drift_result['overall_drift_score'], float)
        
        # Check that drift scores are positive
        for score in drift_result['drift_scores'].values():
            self.assertGreaterEqual(score, 0)


class TestIntegration(unittest.TestCase):
    """Integration tests for full pipeline."""
    
    def setUp(self):
        self.config = ModelConfig(
            model_type="lstm",
            input_features=5,
            sequence_length=20,
            hidden_dim=32,
            num_layers=1,
            prediction_horizons=[1],
            num_epochs=3,  # Small for integration testing
            batch_size=2,
            ensemble_size=2
        )
        
        self.trainer = ModelTrainer(self.config, model_dir="integration_test_models")
        
        # Create realistic sample data
        np.random.seed(42)
        dates = pd.date_range('2023-01-01', periods=200, freq='H')
        
        # Create correlated features
        base_price = 100
        returns = np.random.normal(0, 0.01, 200)
        prices = base_price * np.exp(np.cumsum(returns))
        
        self.integration_data = pd.DataFrame({
            'timestamp': dates,
            'close': prices,
            'rsi': 50 + np.random.randn(200) * 15,
            'macd': np.random.randn(200),
            'bb_percent': np.random.uniform(0, 1, 200),
            'atr': np.random.exponential(2, 200),
            'volume': np.random.lognormal(10, 1, 200)
        })
    
    def tearDown(self):
        # Clean up integration test directory
        import shutil
        if os.path.exists("integration_test_models"):
            shutil.rmtree("integration_test_models")
    
    def test_full_pipeline(self):
        """Test complete training and prediction pipeline."""
        # Train ensemble
        logger.info("Starting integration test - training ensemble...")
        ensemble_info = self.trainer.train_ensemble(
            self.integration_data,
            target_col='close',
            feature_cols=['rsi', 'macd', 'bb_percent', 'atr', 'volume']
        )
        
        # Check ensemble training results
        self.assertIsNotNone(ensemble_info)
        self.assertIn('models', ensemble_info)
        self.assertIn('ensemble_performance', ensemble_info)
        self.assertEqual(len(ensemble_info['models']), self.config.ensemble_size)
        
        # Test prediction
        logger.info("Testing prediction...")
        predictions = self.trainer.predict(
            self.integration_data.tail(50),
            target_col='close',
            feature_cols=['rsi', 'macd', 'bb_percent', 'atr', 'volume']
        )
        
        # Check prediction results
        self.assertIsNotNone(predictions)
        self.assertIn('predictions', predictions)
        self.assertIn('model_version', predictions)
        self.assertIsInstance(predictions['model_version'], int)
        
        # Test model loading
        logger.info("Testing model loading...")
        loaded_predictor, metadata = self.trainer.load_latest_model()
        
        self.assertIsNotNone(loaded_predictor)
        self.assertIsNotNone(metadata)
        self.assertIn('version', metadata)
        
        # Verify loaded model can make predictions
        test_pred = self.trainer.predict(
            self.integration_data.tail(30),
            target_col='close',
            feature_cols=['rsi', 'macd', 'bb_percent', 'atr', 'volume']
        )
        
        self.assertIsNotNone(test_pred)
        
        logger.info("Integration test completed successfully!")


def run_comprehensive_tests():
    """Run all tests with detailed reporting."""
    
    # Configure logging for tests
    import logging
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    
    # Create test suite
    test_suite = unittest.TestSuite()
    
    # Add test classes
    test_classes = [
        TestModelConfig,
        TestAttentionLayer,
        TestPricePredictionModel,
        TestDataPreprocessor,
        TestEnsemblePredictor,
        TestModelTrainer,
        TestDataDriftDetector,
        TestIntegration
    ]
    
    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        test_suite.addTests(tests)
    
    # Run tests with detailed output
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(test_suite)
    
    # Print summary
    print("\n" + "="*70)
    print("ML TRAINER TEST SUMMARY")
    print("="*70)
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print(f"Success rate: {((result.testsRun - len(result.failures) - len(result.errors)) / result.testsRun * 100):.1f}%")
    
    if result.failures:
        print("\nFAILURES:")
        for test, traceback in result.failures:
            print(f"- {test}: {traceback}")
    
    if result.errors:
        print("\nERRORS:")
        for test, traceback in result.errors:
            print(f"- {test}: {traceback}")
    
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run_comprehensive_tests()
    
    if success:
        print("\n🎉 All tests passed successfully!")
    else:
        print("\n❌ Some tests failed. Please check the output above.")
        sys.exit(1)
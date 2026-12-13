import React, { useContext, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { SimulationContext } from '../contexts/SimulationContexts';
import { AuthContext } from '../../contexts/AuthContext';
import Button from '../Common/Button';
import './SimulationControls.css';

const SimulationControls = ({ onEndSimulation }) => {
  const { isSimulationActive, startSimulation, currentScore } = useContext(SimulationContext);
  const { level } = useContext(AuthContext);
  const [showExitConfirm, setShowExitConfirm] = useState(false);

  const handleStart = () => {
    startSimulation();
  };

  const handleEnd = () => {
    setShowExitConfirm(true);
  };

  const confirmEnd = async () => {
    setShowExitConfirm(false);
    await onEndSimulation();
  };

  const scenarios = {
    beginner: [
      { id: 1, name: 'Présentation Vitamine C', difficulty: 'Facile', duration: '5 min' },
      { id: 2, name: 'Arguments clés produit', difficulty: 'Facile', duration: '5 min' },
    ],
    intermediate: [
      { id: 3, name: 'Gestion objections prix', difficulty: 'Moyen', duration: '10 min' },
      { id: 4, name: 'Comparaison concurrents', difficulty: 'Moyen', duration: '10 min' },
    ],
    advanced: [
      { id: 5, name: 'Négociation contrat', difficulty: 'Difficile', duration: '15 min' },
      { id: 6, name: 'Expert Round Table', difficulty: 'Difficile', duration: '15 min' },
    ]
  };

  const currentScenarios = scenarios[level] || scenarios.beginner;

  return (
    <div className="simulation-controls">
      <div className="controls-card">
        <div className="controls-header">
          <h3>🎮 Contrôles</h3>
          <div className="level-indicator">
            <span className="level-label">Niveau</span>
            <span className={`level-value ${level}`}>
              {level === 'beginner' ? '🥉 Débutant' : level === 'intermediate' ? '🥈 Intermédiaire' : '🥇 Avancé'}
            </span>
          </div>
        </div>
        
        {!isSimulationActive ? (
          <div className="controls-section">
            <div className="scenarios-list">
              <h4>Scénarios disponibles</h4>
              {currentScenarios.map((scenario, index) => (
                <motion.div 
                  key={scenario.id}
                  className="scenario-card"
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.1 }}
                  whileHover={{ scale: 1.02 }}
                >
                  <div className="scenario-info">
                    <span className="scenario-icon">🎯</span>
                    <div>
                      <div className="scenario-name">{scenario.name}</div>
                      <div className="scenario-meta">
                        <span>📊 {scenario.difficulty}</span>
                        <span>⏱️ {scenario.duration}</span>
                      </div>
                    </div>
                  </div>
                  <Button 
                    size="small" 
                    onClick={() => startSimulation(scenario.id)}
                  >
                    Commencer
                  </Button>
                </motion.div>
              ))}
            </div>
            
            <div className="tips-section">
              <h4>💡 Conseils</h4>
              <ul>
                <li>Parlez naturellement</li>
                <li>Respectez la réglementation</li>
                <li>Soyez précis sur les bénéfices produit</li>
              </ul>
            </div>
          </div>
        ) : (
          <div className="active-session">
            <div className="session-stats">
              <div className="stat-item">
                <span className="stat-icon">⭐</span>
                <span className="stat-value">{currentScore || 0}</span>
                <span className="stat-label">Points</span>
              </div>
              <div className="stat-item">
                <span className="stat-icon">💬</span>
                <span className="stat-label">Session en cours</span>
              </div>
            </div>
            
            <Button 
              variant="danger" 
              fullWidth
              onClick={handleEnd}
            >
              Terminer la simulation
            </Button>
          </div>
        )}
      </div>
      
      <AnimatePresence>
        {showExitConfirm && (
          <motion.div 
            className="confirm-overlay"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          >
            <motion.div 
              className="confirm-dialog"
              initial={{ scale: 0.9, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.9, opacity: 0 }}
            >
              <h3>Terminer la simulation ?</h3>
              <p>Votre progression sera sauvegardée et vous recevrez un rapport détaillé.</p>
              <div className="confirm-actions">
                <Button variant="secondary" onClick={() => setShowExitConfirm(false)}>
                  Annuler
                </Button>
                <Button variant="danger" onClick={confirmEnd}>
                  Terminer
                </Button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default SimulationControls;
import React, { useContext, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import Navbar from '../components/Layout/Navbar';
import ChatInterface from '../components/Simulation/ChatInterface';
import Avatar from '../components/Simulation/Avatar';
import SimulationControls from '../components/Simulation/SimulationControls';
//import EvaluationReport from '../components/Feedback/EvaluationReport';
import { SimulationContext } from '../contexts/SimulationContexts';
import { AuthContext } from '../contexts/AuthContext';
import './SimulationPage.css';

const SimulationPage = () => {
  const { 
    isSimulationActive, 
    currentScore, 
    currentSession,
    endSimulation 
  } = useContext(SimulationContext);
  const { level, updateUserLevel } = useContext(AuthContext);
  const [showReport, setShowReport] = useState(false);
  const [finalEvaluation, setFinalEvaluation] = useState(null);

  const handleEndSimulation = async () => {
    const evaluation = await endSimulation();
    setFinalEvaluation(evaluation);
    setShowReport(true);
    
    // Check for level up
    if (evaluation.score >= 75 && level === 'beginner') {
      updateUserLevel('intermediate');
    } else if (evaluation.score >= 85 && level === 'intermediate') {
      updateUserLevel('advanced');
    }
  };

  const handleCloseReport = () => {
    setShowReport(false);
  };

  const handleRestart = () => {
    window.location.reload();
  };

  return (
    <div className="simulation-page">
      <Navbar />
      
      <div className="simulation-container">
        {/* Sidebar with controls */}
        <div className="simulation-sidebar slide-in-left">
          <SimulationControls onEndSimulation={handleEndSimulation} />
        </div>
        
        {/* Main chat area */}
        <div className="simulation-main fade-in-up">
          {!isSimulationActive && !showReport && (
            <div className="welcome-screen">
              <motion.div 
                className="welcome-card"
                initial={{ scale: 0.9, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ duration: 0.5 }}
              >
                <div className="welcome-avatar">🤖</div>
                <h2>Bienvenue dans votre session de simulation</h2>
                <p>
                  Vous êtes actuellement au niveau <strong className="level-text">{level === 'beginner' ? 'Débutant' : level === 'intermediate' ? 'Intermédiaire' : 'Avancé'}</strong>.
                  {level === 'beginner' && " Commencez par des scénarios simples pour maîtriser les bases."}
                  {level === 'intermediate' && " Vous maîtrisez les bases. Passez aux scénarios plus complexes !"}
                  {level === 'advanced' && " Excellent niveau ! Affrontez les scénarios les plus difficiles."}
                </p>
                <button className="btn-start" onClick={() => window.location.reload()}>
                  Commencer la simulation 🚀
                </button>
              </motion.div>
            </div>
          )}
          
          {isSimulationActive && (
            <>
              <div className="avatar-section">
                <Avatar />
              </div>
              <div className="chat-section">
                <ChatInterface />
              </div>
            </>
          )}
          
          {showReport && finalEvaluation && (
            <div className="report-screen">
              <motion.div 
                className="report-card"
                initial={{ scale: 0.9, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ duration: 0.5 }}
              >
                <h2>Rapport d'Évaluation</h2>
                <p><strong>Score final :</strong> {finalEvaluation.score} points</p>
                <p><strong>Feedback :</strong> {finalEvaluation.feedback}</p>   
              </motion.div>
            </div>  
          )}
        </div>
        
        {/* Score indicator */}
        {isSimulationActive && currentScore > 0 && (
          <motion.div 
            className="floating-score"
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            transition={{ type: "spring", stiffness: 300 }}
          >
            <div className="score-circle">
              <span className="score-value">{currentScore}</span>
              <span className="score-label">points</span>
            </div>
          </motion.div>
        )}
      </div>
    </div>
  );
};

export default SimulationPage;
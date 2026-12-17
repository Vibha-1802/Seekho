import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/baloo-2/latin-700.css';
import App from './App.jsx';
import { CoachProvider } from './context/CoachContext.jsx';
import './styles.css';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <CoachProvider>
      <App />
    </CoachProvider>
  </StrictMode>,
);

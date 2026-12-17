import React from 'react';
import ReactDOM from 'react-dom/client';
import 'bootstrap/dist/css/bootstrap.min.css';
import 'leaflet/dist/leaflet.css';
import './i18n/i18n';
import './index.css';
import App from './App';
import { ActiveTripProvider } from './context/ActiveTripContext';
import { AuthProvider } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <AuthProvider>
      <ThemeProvider>
        <ActiveTripProvider>
          <App />
        </ActiveTripProvider>
      </ThemeProvider>
    </AuthProvider>
  </React.StrictMode>
);

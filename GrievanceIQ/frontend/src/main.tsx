import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
// Bundle Leaflet styles locally so the map renders even without external CDN access.
import 'leaflet/dist/leaflet.css';
import './index.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>
);

import React from 'react';
import './technical-signals';
import {createRoot} from 'react-dom/client';
import App from './App';
import AccountActivation from './AccountActivation';
import ForgotPassword from './ForgotPassword';
import './styles.css';
createRoot(document.getElementById('root')!).render(<React.StrictMode>{window.location.pathname.replace(/\/$/,'') === '/activate' ? <AccountActivation/> : window.location.pathname.replace(/\/$/,'') === '/forgot-password' ? <ForgotPassword/> : <App/>}</React.StrictMode>);

// === auth.js ===

const clientId = '2s7mcpickfngpblih6psep7onl';
const logoutRedirectUri = 'https://birdtag-frontend-group1.s3.us-east-1.amazonaws.com/index.html';
const loginRedirectUri = 'https://birdtag-frontend-group1.s3.us-east-1.amazonaws.com/callback.html';
const cognitoDomain = 'https://us-east-1dxqxqfici.auth.us-east-1.amazoncognito.com';

// Decode JWT token
function parseJwt(token) {
    try {
        const base64Url = token.split('.')[1];
        const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
        const jsonPayload = decodeURIComponent(
            atob(base64)
                .split('')
                .map(c => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
                .join('')
        );
        return JSON.parse(jsonPayload);
    } catch (e) {
        return null;
    }
}

// Ensure user is authenticated
function checkAuth() {
    const idToken = localStorage.getItem('id_token');

    if (!idToken) {
        // Not logged in, redirect to Cognito login
        window.location.href = `${cognitoDomain}/login?response_type=token&client_id=${clientId}&redirect_uri=${loginRedirectUri}`;
        return;
    }

    const userInfo = parseJwt(idToken);

    if (userInfo) {
        showGreeting(userInfo);
    } else {
        alert('Login failed or token invalid. Please try again.');
        localStorage.removeItem('id_token');
        window.location.href = `${cognitoDomain}/login?response_type=token&client_id=${clientId}&redirect_uri=${loginRedirectUri}`;
    }
}

// Show greeting on top of the page
function showGreeting(userInfo) {
    const name = userInfo.name || userInfo.email || 'User';
    const greeting = document.createElement('div');
    greeting.textContent = `Hello, ${name}!`;
    greeting.style.backgroundColor = '#f0f0f0';
    greeting.style.padding = '10px';
    greeting.style.textAlign = 'center';
    greeting.style.fontWeight = 'bold';
    greeting.style.borderBottom = '1px solid #ccc';
    document.body.insertBefore(greeting, document.body.firstChild);
}

// Setup logout button
function setupLogoutButton() {
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            localStorage.removeItem('id_token');
            window.location.href = `${cognitoDomain}/logout?client_id=${clientId}&logout_uri=${logoutRedirectUri}`;
        });
    }
}

// Initialize auth logic
document.addEventListener('DOMContentLoaded', () => {
    checkAuth();
    setupLogoutButton();
});
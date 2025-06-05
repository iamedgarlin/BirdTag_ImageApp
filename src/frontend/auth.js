// === auth.js ===

const AUTH_CONFIG = {
    clientId: '2s7mcpickfngpblih6psep7onl',
    logoutRedirectUri: 'https://birdtag-frontend-group1.s3.us-east-1.amazonaws.com/loggedout.html',
    loginRedirectUri: 'https://birdtag-frontend-group1.s3.us-east-1.amazonaws.com/callback.html',
    cognitoDomain: 'https://us-east-1dxqxqfici.auth.us-east-1.amazoncognito.com'
};

// === JWT Tools ===
function parseJwt(token) {
    try {
        const base64Url = token.split('.')[1];
        const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
        const jsonPayload = decodeURIComponent(
            atob(base64).split('').map(c => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2)).join('')
        );
        return JSON.parse(jsonPayload);
    } catch (e) {
        console.error('Failed to parse token:', e);
        return null;
    }
}

function getIdToken() {
    return localStorage.getItem('id_token');
}

function removeIdToken() {
    localStorage.removeItem('id_token');
}

// === Navigation Bar ===
function renderNavbar() {
    const navbarHTML = `
        <nav class="navbar">
            <div class="nav-container">
                <a href="upload.html" class="nav-logo">BirdTaging</a>
                <ul class="nav-menu">
                    <li class="nav-item"><a href="upload.html" class="nav-link">Upload</a></li>
                    <li class="nav-item"><a href="query.html" class="nav-link">Query</a></li>
                    <li class="nav-item"><a href="tagging.html" class="nav-link">Manage Tags</a></li>
                    <li class="nav-item"><a href="subscribe.html" class="nav-link">Notification</a></li>
                </ul>
            </div>
        </nav>
    `;

    const navbarContainer = document.getElementById('navbar');
    if (navbarContainer) {
        navbarContainer.innerHTML = navbarHTML;
    }
}

// === Greeting Bar ===
function showGreeting(userInfo) {
    const name = `${userInfo.given_name || ''} ${userInfo.family_name || ''}`.trim() || userInfo.email || 'User';
    const authStatus = document.getElementById('user-info');

    if (authStatus) {
        authStatus.innerHTML = `
            <div class="user-info-container">
                <span class="user-greeting">Hello, ${name}!</span>
                <button id="logoutBtn" class="logout-btn">Logout</button>
            </div>
        `;
        setupLogoutButton();
    }
}

// === Logout ===
function setupLogoutButton() {
    const btn = document.getElementById('logoutBtn');
    if (btn) {
        btn.addEventListener('click', () => {
            removeIdToken();
            window.location.href = `${AUTH_CONFIG.cognitoDomain}/logout?client_id=${AUTH_CONFIG.clientId}&logout_uri=${AUTH_CONFIG.logoutRedirectUri}`;
        });
    }
}

// === Login Error ===
function showLoginError() {
    document.body.innerHTML = `
        <div class="login-error">
            <h2>Login failed or token missing. Please try again.</h2>
            <a href="index.html" class="error-link">Back to Home</a>
        </div>
    `;
}

// === Check Auth ===
function checkAuth() {
    const token = getIdToken();
    if (!token) {
        window.location.href = AUTH_CONFIG.logoutRedirectUri;
        return;
    }

    const user = parseJwt(token);
    if (!user) {
        removeIdToken();
        window.location.href = AUTH_CONFIG.logoutRedirectUri;
        return;
    }

    showGreeting(user);
}

// === Public API ===
window.AuthUtils = {
    parseJwt,
    getIdToken,
    showLoginError,
    renderNavbar,
    checkAuth,
    AUTH_CONFIG
};

// === Init ===
document.addEventListener('DOMContentLoaded', () => {
    renderNavbar();
    checkAuth();
});
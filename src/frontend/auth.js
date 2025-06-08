// === auth.js ===
const AUTH_CONFIG = {
    clientId: '5ik1c2i7hkrls74u2pho2use94',
    logoutRedirectUri: 'https://d28hws2jhhh1z.cloudfront.net/loggedout.html',
    loginRedirectUri: 'https://d28hws2jhhh1z.cloudfront.net/callback.html',
    cognitoDomain: 'https://us-east-1t7l3chkkq.auth.us-east-1.amazoncognito.com'
};

function getIdToken() {
    return localStorage.getItem('id_token');
}

function getAuthToken() {
    return getIdToken();
}

function getCurrentUserEmail() {
    try {
        const token = getIdToken();
        if (!token || !isTokenValid(token)) return null;
        const user = parseJwt(token);
        return user?.email || user?.username || null;
    } catch {
        return null;
    }
}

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

function removeIdToken() {
    localStorage.removeItem('id_token');
}

function isTokenValid(token) {
    if (!token) return false;
    const parsed = parseJwt(token);
    if (!parsed) return false;
    const now = Math.floor(Date.now() / 1000);
    return parsed.exp > now;
}

function renderNavbar() {
    const navbarHTML = `
        <nav class="navbar">
            <div class="nav-container">
                <a href="upload.html" class="nav-logo">BirdTagging</a>
                <ul class="nav-menu">
                    <li class="nav-item"><a href="upload.html" class="nav-link">Upload</a></li>
                    <li class="nav-item"><a href="query.html" class="nav-link">Query</a></li>
                    <li class="nav-item"><a href="tagging.html" class="nav-link">Management</a></li>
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

function setupLogoutButton() {
    const btn = document.getElementById('logoutBtn');
    if (btn) {
        btn.addEventListener('click', logout);
    }
}

function logout() {
    removeIdToken();
    window.location.href = `${AUTH_CONFIG.cognitoDomain}/logout?client_id=${AUTH_CONFIG.clientId}&logout_uri=${AUTH_CONFIG.logoutRedirectUri}`;
}

function showLoginError() {
    const container = document.querySelector('.container') || document.body;
    container.innerHTML = `
        <div class="login-error" style="text-align: center; padding: 40px; margin: 20px;">
            <h2>Login failed or token missing</h2>
            <p>Please login to access this page.</p>
            <div style="margin-top: 20px;">
                <a href="index.html" class="error-link" style="display: inline-block; padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 4px; margin-right: 10px;">Back to Home</a>
                <button onclick="redirectToLogin()" class="error-link" style="padding: 10px 20px; background: #28a745; color: white; border: none; border-radius: 4px; cursor: pointer;">Login Now</button>
            </div>
        </div>
    `;
}

function redirectToLogin() {
    const loginUrl = `${AUTH_CONFIG.cognitoDomain}/login?client_id=${AUTH_CONFIG.clientId}&response_type=token&scope=openid+profile+email&redirect_uri=${AUTH_CONFIG.loginRedirectUri}`;
    window.location.href = loginUrl;
}

function checkAuth() {
    const token = getIdToken();
    if (!token || !isTokenValid(token)) {
        if (token) removeIdToken();
        showLoginError();
        return false;
    }
    const user = parseJwt(token);
    if (!user) {
        removeIdToken();
        showLoginError();
        return false;
    }
    showGreeting(user);
    return true;
}

function requireAuth() {
    const token = getIdToken();
    if (!token || !isTokenValid(token)) {
        if (token) removeIdToken();
        showLoginError();
        return false;
    }
    const user = parseJwt(token);
    if (!user) {
        removeIdToken();
        showLoginError();
        return false;
    }
    showGreeting(user);
    return true;
}

function handleInvalidToken() {
    showLoginError();
}

document.addEventListener('DOMContentLoaded', () => {
    renderNavbar();
    const protectedPages = ['upload.html', 'query.html', 'tagging.html', 'subscribe.html'];
    const currentPage = window.location.pathname.split('/').pop();
    if (currentPage === 'callback.html') return;
    if (protectedPages.includes(currentPage)) {
        requireAuth();
    } else {
        const token = getIdToken();
        if (token && isTokenValid(token)) {
            const user = parseJwt(token);
            if (user) showGreeting(user);
        }
    }
});

window.AuthUtils = {
    parseJwt,
    getIdToken,
    removeIdToken,
    isTokenValid,
    showLoginError,
    renderNavbar,
    checkAuth,
    requireAuth,
    logout,
    redirectToLogin,
    getCurrentUserEmail,
    getAuthToken,
    handleInvalidToken,
    AUTH_CONFIG
};
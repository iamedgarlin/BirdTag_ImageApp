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

function isTokenValid(token) {
    if (!token) return false;

    const parsed = parseJwt(token);
    if (!parsed) return false;

    // Check if token is expired (exp is in seconds, Date.now() is in milliseconds)
    const now = Math.floor(Date.now() / 1000);
    return parsed.exp > now;
}

// === Navigation Bar ===
function renderNavbar() {
    const navbarHTML = `
        <nav class="navbar">
            <div class="nav-container">
                <a href="upload.html" class="nav-logo">BirdTagging</a>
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
        btn.addEventListener('click', logout);
    }
}

function logout() {
    removeIdToken();
    window.location.href = `${AUTH_CONFIG.cognitoDomain}/logout?client_id=${AUTH_CONFIG.clientId}&logout_uri=${AUTH_CONFIG.logoutRedirectUri}`;
}

// === Login Error ===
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

// === Redirect to Login ===
function redirectToLogin() {
    const loginUrl = `${AUTH_CONFIG.cognitoDomain}/login?client_id=${AUTH_CONFIG.clientId}&response_type=token&scope=openid+profile+email&redirect_uri=${AUTH_CONFIG.loginRedirectUri}`;
    window.location.href = loginUrl;
}

// === Check Auth ===
function checkAuth() {
    const token = getIdToken();

    // If no token or invalid token, show login error instead of redirecting
    if (!token || !isTokenValid(token)) {
        if (token) {
            // Remove expired token
            removeIdToken();
        }
        showLoginError();
        return false;
    }

    const user = parseJwt(token);
    if (!user) {
        removeIdToken();
        showLoginError();
        return false;
    }

    // User is authenticated, show greeting and return true
    showGreeting(user);
    return true;
}

// === Check Auth for Protected Pages ===
function requireAuth() {
    const token = getIdToken();

    // If no token or invalid token, show login error
    if (!token || !isTokenValid(token)) {
        if (token) {
            // Remove expired token
            removeIdToken();
        }
        showLoginError();
        return false;
    }

    const user = parseJwt(token);
    if (!user) {
        removeIdToken();
        showLoginError();
        return false;
    }

    // 修复：验证成功后显示用户信息和logout按钮
    showGreeting(user);

    return true;
}

// === Handle Invalid Token (for callback page) ===
function handleInvalidToken() {
    showLoginError();
}

// === Public API ===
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
    handleInvalidToken,
    AUTH_CONFIG
};

// === Init ===
document.addEventListener('DOMContentLoaded', () => {
    renderNavbar();

    // Only check auth on protected pages, not all pages
    const protectedPages = ['upload.html', 'query.html', 'tagging.html', 'subscribe.html'];
    const currentPage = window.location.pathname.split('/').pop();

    // Don't run auth check on callback page
    if (currentPage === 'callback.html') {
        return; // Let callback.html handle its own logic
    }

    if (protectedPages.includes(currentPage)) {
        requireAuth();
    } else {
        // For non-protected pages, just show greeting if user is logged in
        const token = getIdToken();
        if (token && isTokenValid(token)) {
            const user = parseJwt(token);
            if (user) {
                showGreeting(user);
            }
        }
    }
});

function getCurrentUserEmail() {
    const token = getIdToken();
    if (!token || !isTokenValid(token)) return null;

    const user = parseJwt(token);
    return user ? user.email : null;
}

function getAuthToken() {
    return getIdToken();
}
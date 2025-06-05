// === auth.js ===

const clientId = '2s7mcpickfngpblih6psep7onl';
const logoutRedirectUri = 'https://birdtag-frontend-group1.s3.us-east-1.amazonaws.com/loggedout.html';
const loginRedirectUri = 'https://birdtag-frontend-group1.s3.us-east-1.amazonaws.com/callback.html';
const cognitoDomain = 'https://us-east-1dxqxqfici.auth.us-east-1.amazoncognito.com';

// === Decode JWT token ===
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

// === Get id_token from localStorage ===
function getIdToken() {
    return localStorage.getItem('id_token');
}

// === Render navigation bar ===
function renderNavbar() {
    const navbarHTML = `
        <nav class="navbar">
            <div class="nav-container">
                <a href="upload.html" class="nav-logo">BirdTaging</a>
                <ul class="nav-menu">
                    <li class="nav-item"><a href="upload.html" class="nav-link">Upload Files</a></li>
                    <li class="nav-item"><a href="query.html" class="nav-link">Query Files</a></li>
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

// === Display greeting and logout button ===
function showGreeting(userInfo) {
    const name = `${userInfo.given_name || ''} ${userInfo.family_name || ''}`.trim() || userInfo.email || 'User';

    const authStatus = document.getElementById('user-info');
    if (authStatus) {
        authStatus.style.margin = '0';
        authStatus.style.padding = '10px 20px';
        authStatus.style.borderBottom = '1px solid #ccc';

        authStatus.innerHTML = `
            <div style="
                display: flex;
                justify-content: flex-end;
                align-items: center;
                gap: 8px;
                font-weight: normal;
                font-size: 14px;
                color: #333;
            ">
                <span style="white-space: nowrap;">Hello, ${name}!</span>
                <button id="logoutBtn" style="
                    background-color: #e0e0e0;
                    color: #000;
                    border: none;
                    padding: 4px 10px;
                    border-radius: 4px;
                    font-size: 13px;
                    cursor: pointer;
                ">Logout</button>
            </div>
        `;

        setupLogoutButton();
    }
}

// === Logout function ===
function setupLogoutButton() {
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            localStorage.removeItem('id_token');
            window.location.href = `${cognitoDomain}/logout?client_id=${clientId}&logout_uri=${logoutRedirectUri}`;
        });
    }
}

// === Display login error (for shared usage) ===
function showLoginError() {
    document.body.innerHTML = `
        <div style="text-align:center; padding: 40px;">
            <h2>Login failed or token missing. Please try again.</h2>
            <a href="index.html" style="color: blue; text-decoration: underline;">Back to Home</a>
        </div>
    `;
}

// === Check authentication and inject greeting ===
function checkAuth() {
    const idToken = localStorage.getItem('id_token');

    if (!idToken) {
        window.location.href = logoutRedirectUri;
        return;
    }

    const userInfo = parseJwt(idToken);
    if (!userInfo) {
        localStorage.removeItem('id_token');
        window.location.href = logoutRedirectUri;
        return;
    }

    showGreeting(userInfo);
}

// === Export for reuse in callback page ===
window.AuthUtils = {
    parseJwt,
    getIdToken,
    showLoginError,
    renderNavbar
};

// === Initialize on load ===
document.addEventListener('DOMContentLoaded', () => {
    renderNavbar();
    checkAuth();
});
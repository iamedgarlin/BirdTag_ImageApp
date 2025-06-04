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
            atob(base64).split('').map(c => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2)).join('')
        );
        return JSON.parse(jsonPayload);
    } catch (e) {
        return null;
    }
}

// Get id_token from localStorage
function getIdToken() {
    return localStorage.getItem('id_token');
}

// Display greeting and logout in one line
function showGreeting(userInfo) {
    const name = `${userInfo.given_name || ''} ${userInfo.family_name || ''}`.trim() || userInfo.email || 'User';
    const authStatus = document.getElementById('user-info');
    authStatus.innerHTML = `
        <div style="
            display: flex;
            justify-content: flex-end;
            align-items: center;
            gap: 12px;
            font-weight: 500;
            color: #333;
            flex-wrap: nowrap;
            white-space: nowrap;
        ">
            <span>Hello, ${name}!</span>
            <button id="logoutBtn" style="
                background-color: #e0e0e0;
                color: #000;
                border: none;
                padding: 6px 12px;
                border-radius: 6px;
                font-size: 14px;
                cursor: pointer;
            ">Logout</button>
        </div>
    `;
    setupLogoutButton();
}

// Logout functionality
function setupLogoutButton() {
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            localStorage.removeItem('id_token');
            // Attempt Cognito logout, then manually redirect to index
            fetch(`${cognitoDomain}/logout?client_id=${clientId}&logout_uri=${logoutRedirectUri}`)
                .catch(() => { }) // swallow errors
                .finally(() => {
                    window.location.href = logoutRedirectUri;
                });
        });
    }
}

// Ensure user is authenticated
function checkAuth() {
    const idToken = localStorage.getItem('id_token');
    if (!idToken) {
        window.location.href = logoutRedirectUri;
        return;
    }

    const userInfo = parseJwt(idToken);
    if (!userInfo) {
        alert('Login failed or token invalid. Please try again.');
        localStorage.removeItem('id_token');
        window.location.href = logoutRedirectUri;
        return;
    }

    showGreeting(userInfo);
}

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    checkAuth();
});
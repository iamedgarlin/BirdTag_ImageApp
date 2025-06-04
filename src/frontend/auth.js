// auth.js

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

// 获取 id_token
function getIdToken() {
    return localStorage.getItem('id_token');
}

// 检查是否登录并展示用户名
function checkAuthAndDisplayUser() {
    const idToken = getIdToken();
    if (!idToken) {
        alert("Please log in first.");
        window.location.href = "index.html";
        return;
    }

    const userInfo = parseJwt(idToken);
    if (!userInfo) {
        alert("Invalid token. Please log in again.");
        localStorage.removeItem('id_token');
        window.location.href = "index.html";
        return;
    }

    // 显示用户名
    const name = userInfo.name || userInfo.email || "User";
    const greeting = document.createElement("div");
    greeting.textContent = `Hello, ${name}!`;
    greeting.style.backgroundColor = "#f0f0f0";
    greeting.style.padding = "10px";
    greeting.style.textAlign = "center";
    greeting.style.fontWeight = "bold";
    greeting.style.borderBottom = "1px solid #ccc";
    document.body.insertBefore(greeting, document.body.firstChild);
}
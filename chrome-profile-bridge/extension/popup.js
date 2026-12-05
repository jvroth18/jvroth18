const button = document.querySelector("#grant");
const status = document.querySelector("#status");

button.addEventListener("click", async () => {
  try {
    const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
    const url = new URL(tab.url);
    if (!["http:", "https:"].includes(url.protocol)) {
      throw new Error("Open a website first.");
    }
    const granted = await chrome.permissions.request({origins: [`${url.protocol}//${url.hostname}/*`]});
    status.textContent = granted ? `Access granted for ${url.hostname}` : "Access declined.";
  } catch (error) {
    status.textContent = error.message;
  }
});

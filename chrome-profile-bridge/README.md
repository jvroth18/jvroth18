# T3 Chrome Bridge

Use a local command from T3 to read and operate approved sites in your existing Chrome profile. The extension connects over Chrome Native Messaging. The CLI connects over a private Unix socket on the Mac.

## Install on macOS

1. Run `python3 bridge.py install` from this directory. It installs the host under `~/.t3-chrome-bridge`, registers it with Chrome, and installs the CLI at `~/.local/bin/t3-chrome`.
2. In the Chrome profile you use with T3, open `chrome://extensions`, enable Developer mode, and use **Load unpacked** to select `~/.t3-chrome-bridge/extension`.
3. Run `~/.local/bin/t3-chrome status` to verify the connection.
4. Open a site you want to automate. In Chrome’s Extensions menu, open **T3 Chrome Bridge**, click **Allow T3 on this site**, and approve Chrome’s site permission. Chrome remembers the grant for that site. Manage grants in the extension’s **Details** under **Site access**.

## Use from T3

```sh
t3-chrome open https://example.com/
t3-chrome snapshot
t3-chrome click @1
t3-chrome type @2 "example text"
t3-chrome close
```

Use the references from the current snapshot and check them again after navigation. Each thread can open one background tab, identified by `T3CODE_THREAD_ID`. With no thread ID, the CLI uses a shared terminal tab. The bridge supports top-level page controls and ordinary text fields. It uses DOM events, so sites that require trusted keyboard or pointer events may behave differently. Chrome must be running. After a browser restart, open a fresh tab for the thread.

Only install this extension in the Chrome profile you intend to automate. Local processes running as your macOS account can use the socket. The extension can read and interact with granted sites using your existing sign-in. Keep Chrome’s site grants limited to sites you want to automate.

To update, rerun the installer and reload the extension from `chrome://extensions`. To disconnect the bridge, disable the extension in Chrome.

## View the browser remotely

Set up [Chrome Remote Desktop](https://support.google.com/chrome/answer/1649523) on the Mac once. Use the same Google account to reach the Mac from your other device.

Run `t3-chrome view` whenever you want to see or take over the browser. It returns the remote access link and brings this T3 thread's tab forward if it has one. You can also connect directly to the Mac from Chrome Remote Desktop at any time. The remote session shows Chrome's full window, including browser dialogs and the saved-login picker. When you finish, leave the tab open and tell T3 to resume.

## Finish a sign-in remotely

When the bridge's tab reaches a login page, run `t3-chrome signin`. The command brings that exact tab forward and returns the login site's origin and a remote access link. From the remote device, connect to the Mac, choose the saved account in Chrome, and finish any verification. Leave the tab open so the same T3 thread can resume.

To remember which entry to select for that site's login, use `t3-chrome signin --account 'work@example.com'`. The label is stored locally and can be removed with `t3-chrome signin --forget-account`. Use only a username or account label. The command leaves password entry and account selection in Chrome. It doesn't return saved passwords. If several services redirect to the same login origin, they share that origin's account label.

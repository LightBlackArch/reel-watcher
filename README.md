# Reel Watcher

Your friends spam you with reels on Instagram? Watch them all in one go, fullscreen, and answer each one without ever opening the chat.

![Reel Watcher](screenshot.png)

Pick a friend, watch, type, press Enter. Your answer lands in the chat **as a reply to that reel** and the next one plays. It starts with the oldest one you haven't answered.

## Install

**Windows:** press the Windows key, type `powershell`, press Enter, paste this:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/LightBlackArch/reel-watcher/main/install.ps1 | iex"
```

**Mac and Linux** (Ubuntu, Mint, Debian, Arch, Fedora...): open a terminal, paste this:

```sh
(curl -fsSL https://raw.githubusercontent.com/LightBlackArch/reel-watcher/main/install.sh || wget -qO- https://raw.githubusercontent.com/LightBlackArch/reel-watcher/main/install.sh) | sh
```

That's all. It opens by itself, you log in to Instagram once, and from then on it's in your apps as **Reel Watcher**. To update, paste the same line again.

## Answer all at once

Type your answer and press **Answer all**. It asks you twice, then sends that text as a reply to every open reel of that friend (reels you skipped are left out). It takes about 5 to 10 seconds per reel, because many equal messages at once look like spam to Instagram. **Stop** or closing the window ends it, and whatever wasn't sent stays open. If Instagram doesn't confirm one, it stops by itself.

## Keys

| Key | Does |
|---|---|
| Enter | send the answer, next reel (empty = skip) |
| Shift + Enter | new line |
| Shift + Up / Down | one reel back / forward |
| Space | pause (while nothing is typed) |
| Left / Right | photos in a post |
| Esc | back to your friends |

The number on the right is the speed.

## Good to know

- **Use it at your own risk.** Instagram doesn't like automation and could limit or ban an account. This project has nothing to do with Instagram or Meta.
- Your friend sees "Seen", like when you open the chat normally.
- Everything stays on your computer. There is no server, no AI and no tracking, and I never see your login.
- Your login is saved in `.local/share/reel-watcher` in your home folder. **Never send that folder to anyone.**
- A reel counts as answered when you *replied to it*, on any device. A heart or a normal message doesn't count.
- "11+ to watch" means Instagram has only loaded the newest messages. Open the chat once to get the real number.
- It needs Chrome, Edge or Chromium. The installer gets one if you have none.

## Uninstall

Delete the folder `.local/share/reel-watcher` in your home folder and the Reel Watcher icon.

## How it works

`watch.py` opens instagram.com in its own browser window and puts the player (`player.html`) on top. `ig.js` reads the chat from the page, and answers are typed into the real chat. If Instagram changes its site, `ig.js` is what breaks, so please open an issue.

`uv run --script test_watch.py` tests everything on a fake chat, `watch.py --dry-run` does everything except send.

## License

[MIT](LICENSE)

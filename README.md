# d8-mysql

Standalone asynchronous MariaDB / MySQL database resource for Day8 — modeled after FiveM's `oxmysql`.
Keeps **Day8Core** 100% database-agnostic and separate from **ORP** or any other framework.

## Usage in any resource (ORP, custom jobs, etc.)

Add `dependencies { 'd8-mysql' }` to your `resource.lua`, then call its exports:

```lua
local MySQL = exports['d8-mysql']

MySQL:ready(function()
    MySQL:query('SELECT id, cash FROM players WHERE steam = ?', { steamId }, function(rows, err)
        if err then print('SQL error:', err) return end
        print('Found rows:', #rows)
    end)

    MySQL:single('SELECT cash FROM players WHERE steam = @steam', { steam = steamId }, function(row)
        if row then print('Cash:', row.cash) end
    end)

    MySQL:scalar('SELECT COUNT(*) FROM players', function(total)
        print('Total players:', total)
    end)

    MySQL:insert('INSERT INTO players (steam, cash) VALUES (?, ?)', { steamId, 500 }, function(insertId)
        print('Created player id:', insertId)
    end)

    MySQL:update('UPDATE players SET cash = cash + ? WHERE steam = ?', { 100, steamId }, function(affected)
        print('Updated rows:', affected)
    end)

    MySQL:transaction({
        { query = 'UPDATE players SET cash = cash - ? WHERE steam = ?', values = { 100, fromSteam } },
        { query = 'UPDATE players SET cash = cash + ? WHERE steam = ?', values = { 100, toSteam } },
    }, function(ok, err)
        print('Transfer ok:', ok, err)
    end)
end)
```

## Server setup
1. Run `bridge/d8_mysql_bridge.py` alongside your MariaDB server (binds `127.0.0.1:3307` by default, prepared statements only).
2. Allow `127.0.0.1` in `day8.cfg`:
   ```cfg
   day8_httpAllow "127.0.0.1, day8.steelhullstudio.nl"
   ```
3. Set `Config.Endpoint` and `Config.Token` in `resources/[d8]/d8-mysql/config.lua` (never commit tokens to git).
4. Add `ensure d8-mysql` to `resources/resources.cfg` before ORP or other resources that depend on it.

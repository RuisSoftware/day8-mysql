-- d8-mysql defaults (override in config.lua or via day8.cfg: d8-mysql.Endpoint "http://127.0.0.1:3307")
-- Remember to allow the bridge host in day8.cfg: day8_httpAllow "127.0.0.1, day8.steelhullstudio.nl"
Config = {
    Endpoint = 'http://127.0.0.1:3307',
    Token = '',               -- Bearer token shared with d8_mysql_bridge.py (keep in day8.secrets.cfg as d8-mysql.Token or local config.lua)
    SlowQueryMs = 200,        -- warn in server console when a query exceeds this duration
    Debug = false,
}

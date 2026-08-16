-- Grain: player_id, one row per player with at least one sportsbook
-- bet -- a player with zero bets simply has no row here, and
-- player_features.sql coalesces every column below to 0 for them.

select
    player_id,
    avg(case when bet_type = 'multiple' then 1.0 else 0.0 end) as pct_multiple_bets,
    avg(case when status = 'cashout' then 1.0 else 0.0 end) as cashout_rate,
    avg(case when status = 'void' then 1.0 else 0.0 end) as void_rate,
    avg(odds) as avg_odds,
    avg(case when odds > 20 then 1.0 else 0.0 end) as pct_high_odds_bets,

    -- actual_win_rate vs. avg_implied_probability is the "beating the
    -- house" signal, straight from the Roobet job description: if a
    -- player's actual win rate consistently exceeds what their own
    -- odds implied, they're winning more than the house priced in --
    -- either luck, or something worth a closer look.
    sum(case when status = 'won' then 1 else 0 end)::double
        / nullif(sum(case when status in ('won', 'lost') then 1 else 0 end), 0) as actual_win_rate,

    -- AVG(1/odds) restricted to won/lost bets only -- the CASE has no
    -- ELSE, so void/cashout rows contribute NULL and avg() ignores
    -- them, matching the same won/lost restriction as actual_win_rate.
    avg(case when status in ('won', 'lost') then 1.0 / odds end) as avg_implied_probability

from {{ ref('stg_sportsbook_bets') }}
group by player_id

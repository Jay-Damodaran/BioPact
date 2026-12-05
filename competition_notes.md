**Judging Notes**
- The panel judges together on three criteria: 
    - inventive: Is it something new?
    - innovative: Does it solve a real user problem?
    - health outcome: Could it improve or save lives?
- I believe they will also consider whether you use the sensorBio API

Sensorbio API: https://developers.sensorbio.com/#description/introduction
Sensorbio MCP: https://github.com/GetSensr-io/sensorbio-mcp-server 

**General Project Notes**
- allow pact-making with strangers with similar profiles in addition to friends you can add
    - by similar profiles, I mean people with similar biometrics pertaining to a goal. For example, if we know already that someone runs a lot from their excercise data, we should pair them with other people of similar activity levels during match making phase with strangers out of fairness
- a lot of people may have similar goals, but not completely identical, so when we form pacts and create leaderboards, it may make more sense to do it by goal completion percentage if we can't find someone close enough
    - if someone wants to go to go to the gym 3 days a week and another wants to workout 4 days, we could rank them by goal completion percent rather than the raw count
- security is important since we are using people's private health data and have a terms & conditions so people are aware what data is getting shared with other people
- for pact validation/enforcement through the biometrics, we will use a cache/precomputed database along with an AI Agent. 
    - When someone enters a new pact idea, if there is a cache hit, we can just use the precomputed or hardcoded list of relevant biometrics and thresholds pertaining to the goal. 
    - In the case where someone produces a substantially different goal, we use an AI agent to analyze the query, do research, and identify relevant biomarkers and thresholds needed to track that goal. 
        - If we can't measure the goal with the relevant biomarkers provided by sensorBio wearable, the agent should say this, and we can tell the user
        - After the agent produces a biomarker validator, this goal + relevant sensorbio metrics are moved to the cache/database, but there will be a field stating user approved or not. That way, if the user tests the pact measuring setup and finds it isn't measuring goal progress correctly, they can reject it and we can note this in our db, so any future retrievals will have this context. 
- allow people to send motivational messages to others, so people lower down in the leaderboard don't feel demotivated
- have a solo goal tracking mode, so people don't feel pressure to form pacts if they don't want


**Unresolved Topics**
- How to make this substantially more innovative than the alternatives. Read research pdf for more context?
    - Partly addressed: see "Research Summary" and "Skill-Based Matchmaking" below
- How to reward goal progression? We would prefer not to use money, which would make this like a betting app?
    - Proposal: sponsor discounts, see "Rewards: Sponsor Discounts" below
- Related to previous, but how do we make this more fun to motivate people to reach health goals?


**Research Summary (reserch.pdf)**
- Main advice: build a "fair-play pact engine," not "who sleeps/exercises the most"
    - Suggested pitch line: "The first wearable game where everyone competes against their own normal, rest can win, and the goal under pressure is bouncing back, not being calm."
- Score everyone against their own baseline, like a golf handicap, and cap scores at the top (+2 SD) so "more" stops paying. This lets a beginner beat a marathoner
    - Raw leaderboards are already done (WHOOP Teams, Whoopal, Fitbit). Fitbit removed Challenges on March 27, 2023 for lack of active users
- Sleep: score regularity (consistent sleep timing), not hours. Regularity predicts mortality better than duration (Windred et al., SLEEP 2024, ~61k UK Biobank participants). Only count nights in a 7-9 h band; under 6 h scores zero
    - "Most sleep" contests can feed sleep anxiety ("orthosomnia")
- Rest days can win: a low-recovery rest day earns full points, so we don't push overtraining
- Drop "calmest during a presentation": speaking changes breathing, which changes HRV, so a wrist sensor can't measure nerves during a talk. Score how fast heart rate returns to normal AFTER the event instead ("bounce-back duel")
- Biggest technical risk: the REST API seems to give only ~1 HRV reading per 5 minutes. Beat-to-beat data is only in the Mobile SDK live stream. Confirm SDK live-stream access first; if we can't get it, run the duel on before/after manual scans + HR only
- Suggested pacts:
    - Rhythm Pact (sleep regularity): /v1/sleep, /v1/sleep/details/day
    - Beat Your Normal (movement + recovery): /v1/step/details, /v1/activities, /v1/scores
    - Bounce-Back Duel (live, on stage): SDK live stream, fallback to manual scans + resting HR
- Demo idea: replay all 20 participants' data and show fair scoring produces more different winners than raw totals, then a live duel, then the debrief screen
- Incentives: avoid cash bets (Pact/GymPact was shut down after an FTC settlement in 2017). Social comparison inside a team pact has the best trial evidence (STEP UP, JAMA IM 2019: competition was the only arm still beating control at follow-up)
- Safeguards: personal baselines, capped scores, rest-day credit, stress data private by default, never rank HRV between people, no last-place shaming, and a "health condition / medication" toggle that switches someone to completion-only scoring (beta blockers and arrhythmias break HR/HRV comparisons)


**Rewards: Sponsor Discounts**
- Idea: winners get coupons/discounts on popular sports and health products. Users get deals they actually want, and brands get advertising to people committed enough to compete
- Two risks from the research to design around:
    - Prizes you compete for can backfire. Deci et al. (meta-analysis of 128 studies) found expected, performance-based tangible rewards reduce intrinsic motivation; unexpected rewards did not. Coupons for 1st place are that kind of prize, and they'd keep rewarding the same fit people
    - Not new on its own: Sweatcoin already trades steps for brand discounts. Expect a judge to ask about it
- How to keep the idea and avoid both:
    - Reward beating your own normal / finishing the pact, not placing 1st. Everyone who qualifies earns it. This is our answer to "isn't this Sweatcoin?": they reward raw steps, we reward personal improvement verified by biometrics
    - Make rewards surprise drops after a pact ends, not advertised prizes. Keep the debrief and team pact as the main reason to play
    - Match the reward to the goal: sleep pact -> sleep product deal, running pact -> running gear
    - Reward comebacks: Milkman et al. (Nature 2021, 61k gym members) found the best intervention rewarded returning after a missed workout
    - Sponsors never see health data. The app picks the reward; sponsors only see total redemption counts. Real coupons give more reason to cheat, which makes biometric verification a selling point
- Demo: use Sensor Bio as the first sponsor in the mock-up (e.g. "beat your normal 3 weeks in a row, get a discount on the band"). Use a generic placeholder brand for anything else, no real logos without permission


**Skill-Based Matchmaking**
- People already wear the strap, so we have months of data. Use it to put people in tiers with similar fitness (e.g. resting HR, weekly active minutes, HR recovery)
- Months of history fixes the research's main weakness (a 1-week baseline is noisy) and is hard to game: nobody slacks for months to lower their baseline
- Scoring shifts with tier: "the better you are, the more your raw numbers count"
    - Bottom tiers: 100% improvement vs. your own baseline (beginners improve fast and gain the most health benefit)
    - Middle tiers: a mix of improvement and raw numbers
    - Top tier: mostly raw numbers (advanced people improve slowly, so improvement-only would feel stuck)
- Things to handle:
    - Raw numbers bring back the overtraining risk. Only count training while the person's load stays safe: compare last week's load to last month's, and stop counting above ~1.5x (Gabbett 2016 links spikes around that level to more injuries). Also don't count training on low-recovery days. The strap becomes a referee for safe training
    - Check what the API actually reports. Miles and pace usually need GPS; the strap may only give steps, activities, HR and HR zones. Time in HR zones may be a better advanced metric
    - Promotion/relegation between tiers each period (like Duolingo leagues) so nobody is stuck in last place. Research (Kohler effect studies) shows always being the weakest member makes people quit. Moving up is a good moment for a sponsor reward
    - Sleep regularity and stress recovery have no "advanced" version, so score those on improvement for everyone; use tiers only for fitness pacts
    - Keep the health condition / medication toggle so HR data doesn't put someone in the wrong tier
- Demo: the 20 participants probably only have a few days of data, so generate a few months of realistic sample history, run matchmaking on it, and say it's simulated
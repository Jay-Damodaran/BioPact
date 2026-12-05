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
- How to reward goal progression? We would prefer not to use money, which would make this like a betting app?
- Related to previous, but how do we make this more fun to motivate people to reach health goals?
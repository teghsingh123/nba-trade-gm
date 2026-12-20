// "Pick your team": all 30 teams in a grid of 6 columns x 5 rows, logo and name.

import { teamLogoUrl, type Team } from "./api"

type Props = {
    teams: Team[]
    onPick: (team: Team) => void // a function prop: the parent decides what picking does
    onBack: () => void
}

export default function TeamGrid({ teams, onPick, onBack }: Props) {
    return (
        <>
            <h1>Pick your team</h1>
            <p>
                <button onClick={onBack}>Back</button>
            </p>
            <div className="team-grid">
                {teams.map((t) => (
                    <button key={t.abbreviation} onClick={() => onPick(t)}>
                        <img src={teamLogoUrl(t.nba_team_id)} alt="" width={64} height={64} />
                        <br />
                        {t.city}
                        <br />
                        <b>{t.nickname}</b>
                    </button>
                ))}
            </div>
        </>
    )
}

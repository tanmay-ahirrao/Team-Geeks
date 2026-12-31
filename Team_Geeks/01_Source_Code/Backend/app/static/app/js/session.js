/* Sign-in state and the one table that maps backend statuses to the six timeline stages. */
let tk=LS.g('ss_tok')||'',live=false,backend=false,hist=[];
const EMPTY={ref:'—',stage:-1,sens:false,disputed:null,list:0,res:0,pro:0};
/* THE ONLY place backend statuses are mapped to the six timeline stages. No database status is added.
   RECEIVED -> 0 Registered | TRIAGED, SENSITIVE_HOLD -> 1 Reviewed | IN_PROGRESS, ESCALATED, DISPUTED_REOPENED -> 3 Under investigation
   RESOLVED, CITIZEN_SATISFIED -> 5 Resolved. Assignment to a department happens together with the move to IN_PROGRESS,
   so stage 2 (Forwarded) is shown as done from then on, dated from the same transition.
   Stage 4 (Resolution in progress) has no status of its own: it is merged with stage 3, stays 'upcoming' while work is
   in progress, and is completed together with Resolved. Stages skipped by the backend borrow the date of the next real
   transition; a stage with no real transition shows no date. */
const STAGE={RECEIVED:0,TRIAGED:1,SENSITIVE_HOLD:1,IN_PROGRESS:3,ESCALATED:3,DISPUTED_REOPENED:3,RESOLVED:5,CITIZEN_SATISFIED:5,CLOSED:5};
const SM=STAGE,stageOf=st=>STAGE[st]!==undefined?STAGE[st]:1;
const utc=s=>/Z|\+/.test(s)?s:s+'Z';

# PrimMorph Workspace Handoff

## Update 2026-12-05 (evening): equivalence-aware reward step 0 = NOT established on real drafts

Read `paper/research/CLAUDE_PROGRESS_2026-12-05_EQUIV_REWARD_ZH.md` first. User switched from benchmark to method.
Requirement-eval paid run stopped at 5/40 dev extractions ($0.10 total, 0 GPU, kept as partial). New CPU reward
(alias/split/merge/path invariant) passes synthetic transforms (invariant .92-1.00 vs Edge F1 .05-.20; errors
caught .75-.93) but fails real newTest12 items: C2 vs C3 AUC .24, C2 vs C1 .62, 60/85 C2 judged missing endpoint
(lexical correspondence). 0b GPT-5.6 correspondence ran ($0.58): AUC .58, invariance .98->.62 (mapping unstable even under id shuffle), C1 over-accepted -> FAIL; 0c 5-vote ($2.92) AUC .65 inv .71 FAIL. Best-of-8 Qwen3-8B dev40 (job 30219941, 0.62 A100-h): equiv-MBR Edge .253 < logprob_mean .315 (CI excl 0), < random .274, = EdgeF1-MBR .262; NOT a win. Total API $3.60.

## Update 2026-12-05 (later): user resumed, CPU-only round done

Read `paper/research/CLAUDE_PROGRESS_2026-12-05_A_B_WEEK1_ZH.md` first. Task B (domain expansion x
LNS/random/conflict, 144 CPU trials) -> STOP: conflict selection not significantly better (5-1, p=.219),
only source12 stable and already solved classically; strict outputs not visibly more readable.
Task A: 276 newTest12 reference requirements classified (C1..C5/unknown); source-confirmable strict
score ~= Edge F1, lenient diverges (T2A .81 vs Qwen .94). Only listed GPU/paid next steps; none run.

## Current Status: Paused (2026-12-05)

Read `paper/research/CLAUDE_CODE_HANDOFF_2026-12-05_PAUSED_ZH.md` first.
The user stopped research; the latest request authorized documentation only.
Do not resume experiments, training, remote jobs, downloads or paid calls without
an explicit new request. Historical active/next-submit notes below are not authorization.
The handoff includes the previously unindexed DiagramAgent Code_Agent12 terminal
run (job30031293,12 complete/9 native renders,not full-agent efficacy or SOTA).

Claude Code and Codex alternate on this research project. `CLAUDE.md` and `AGENTS.md`
carry the same entry points; update both when you finish a round. Start with:

- `paper/research/CODEX_PROGRESS_2026-12-02_CARRIER_METRIC_RESULTS_ZH.md` (latest cached representation assay;
  reuse4eligible/16source carrier cases,16existing DOT cells,not new transforms or model outputs;
  self-reference Edge node-forward1/node-reverse.794823/edge-forward=edge-reverse.836029;
  all4 edge-form directions indistinguishable,conditional closed form2m/(2m+3),not benchmark score or novel theorem;
  3tests/27hash/16independent metric replays,0API/GPU/training;no reward replacement or training promotion;section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_TYPED_CONTEXT_RESULTS_ZH.md` (latest classical heterogeneous retrieval;
  prior node-context control reused as history,not renamed;110weak roles/16exposed sources/12unavailable roles;
  supported18 top3 label4/scope3/local7/rotated3,3coverage wins on2sources,local exact sets0;
  6tests/1320independent shortlist replays/392ID-order score controls,0API/GPU/training/edit;
  BERT-INT/DCG-SQL mechanism reading,not reproduction or SOTA;no training promotion;section7)

- `paper/research/CODEX_PROGRESS_2026-12-02_MATCHED_GAP_ADMISSIBILITY_ZH.md` (latest cached gap audit;
  previous128-endpoint review already complete,do not repeat;16 matched gaps weak-reviewed11reject/4unknown/1admissible;
  fixed-assignment score-only counterfactual Text.336901->.370568 all/.336901 admissible,
  Qwen.347852->.398974 all/.353024 admissible,not automatic method or semantic gold;
  5tests/39hash/72independent-formula replays/6means,0GPU/API/training;stop this fixed-node repair training;sections5-6)

- `paper/research/FAILURE_DRIVEN_LITERATURE_DECISION_2026-12-02_ZH.md` (latest failure-first research decision;
  six cached blocks/27rows/372score slots/81means reconciled,not independent samples or SOTA table;
  nine primary-source paper mechanisms mapped to grounding/no-op/harmful edit/geometry failures;
  VISTA/VIVA overlap explicit,old paired mechanism still negative,no renamed novelty;
  0API/GPU/training/generation;next complete newTest12 cached correspondence audit before any learning;sections4-5,8)

- `paper/research/CODEX_PROGRESS_2026-12-02_RESERVATION_CANVAS_RESULTS_ZH.md` (latest terminal shared canvas control;
  v1 frame/actual-glyph invariant failure retained,v2 70exports/140browser scenes/24slots/6tests;
  strong fallback unchanged Text12/Qwen7,raw reserved Qwen5->4 due owner tie,not human-readability loss;
  root-only70/quality140 replays,120panels67PNGs206browser loads,twoPNG agent reviews;
  0API/models/GPU/native calls,stop same label/canvas scaleup;next official-metric comparable-gap synthesis,section7)

- `paper/research/CODEX_PROGRESS_2026-12-02_LABEL_RESERVATION_RESULTS_ZH.md` (latest terminal classical label-footprint control;
  all24 slots/24native calls48.500s,Text2Arch11->11/Qwen4->5 but strong fallback12->12/7->7;
  04collisions cleared but detached labels;10only win already covered by original,18overlap native failure retained;
  22tests/23export+79label replays/14aliases,120panels51PNGs196browser loads;static audit gaps disclosed and terminal receipt added;
  0API/models/GPU,no SOTA/learning gate;do not scale detached-label mechanism,goal active;section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_VISTA_TRANSPORT_RESULTS_ZH.md` (latest terminal transport sensitivity;
  24slots/23native PNG+SVG,304existing controlpoints restored without other XML changes,46calls81.308s;
  sampled hits57->55,2count wins/0count losses but1new collision pair;7hit slots/2invisible loops remain;
  8tests/220independent hashes,1440+390 browser checks,2PNG self-review,0model/API/GPU jobs;
  not full VISTA or novel algorithm/SOTA;originals frozen,goal active;sections4-5 research decision)

- `paper/research/CODEX_PROGRESS_2026-12-02_INSTANCE_OPPORTUNITY_STOP_ZH.md` (latest source-only opportunity gate;
  all16 exposed training-role sources/32slots:20no certified witness,5unknown,2panel alias candidates,1incomplete,4missing;
  2sources below frozen3-source launch gate,no joint-instance training;old Nov19 proposal/Nov21 transaction and negative edit12 already exist;
  8tests/31hashes/2Cgraph witnesses,first auxiliary exit139 retained then held-object parse exit0;0API/GPU/models;
  prior-experiment skill gate added,do not repeat namespace/prompt/interface work;goal active,section5)

- `paper/research/CODEX_PROGRESS_2026-12-02_PREDICTED_BASELINES_ZH.md` (latest terminal cached-prediction classical comparison;
  12 exposed sources x2 generators,24ELK+38Wue calls; Text2Arch ELK8/Full11/guard12 vs Qwen7/4/7 per12;
  5Wue unsupported slots(4scope/1label) and2source attribute gaps retained;71SVG text calibration leaves owner scores unchanged;
  VISTA23native PNG/SVG,2invisible loops,8slots/7sources sampled node-hit witnesses,not full VISTA ranking;
  120paired panels/109images,CSV+TeX uncompiled;0model/API/GPU jobs;stop unchanged spatial/memory scaleup;
  no SOTA or validated new mechanism;section6 one conditional instance-state joint-edit hypothesis,goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_CONTINUOUS_PORT_RESULTS_ZH.md` (latest terminal CPU negative mechanism control;
  24 exposed sources x4 arms/96slots,96LP passes/192primals/92scoreable returns; all arms17qualified/18returned strict,0newstrict;
  source05 arrow clusters4->2 in all/random/conflict equally,remaining2 close pairs worsen;no selection advantage;
  34freeze tests+11independent probes,96exports/858ellipse endpoints audited,actual node movement0/no explicit-lock cases;
  27PNG/120panels,TeX uncompiled;0GPU/API/models,no live work;stop selection training,goal active;section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_VISTA_AND_METHOD_DECISION_ZH.md` (latest CPU strong-backend qualification;
  official VISTA0801672 unchanged,24 cached fixed-IR slots/23XML exports,1 overlapping-scope rejection retained;
  296nodes309edges topology-label projection,4none-arrow loops gain arrows;304router points0XMLwaypoints,no full semantic/pixel certification;
  public normalizer flattens2case groups,duplicate-label binding risk;6local+7upstream tests,188hashes;
  0GPU/API/models,no E2E/SOTA; stop unchanged path feedback/head/finite-pool expansion;
  candidate spatial-domain expansion must beat same-domain classical LNS before training,goal active;sections4-6)

- `paper/research/CODEX_PROGRESS_2026-12-02_DEPENDENCY_FEEDBACK_RESULTS_ZH.md` (latest terminal negative;
  job30000486 COMPLETED17:16,72/72 calls,48editors0semantic changes,Edge official.336901/Qwen.347852 unchanged;
  45findings26satisfied/9schema-binding/7quote/3gaps,source review not gold; frozen gate FAIL;
  separate CPU all-gap6edge control clears3gaps but officialEdge.336526/QwenallEdge.241870,48matches unchanged;
  v1tuple/list failure retained,v2 recovered; independent execution/quality/source audits,13tests,72PNG/TeX8rows;
  150764input/24864output,0API/training/newjob,stop unchanged feedback expansion;goal active,section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_DEPENDENCY_REVIEW_READY_ZH.md` (latest verified wait plus review preparation;
  same30000486 PENDING Priority confirmed by sacct/squeue,0newGPU/API/training/inference;
  offline gallery4tests,24cachedPNG/72panels/48unreviewed editors,51hashes/24links checked;
  2PNG source self-checks,CUA file URL denied so no browser layout verification; frozen pilot unchanged;
  follow SAME job,terminal collect/completion_audit then gallery,goal active,no new efficacy/SOTA;section3)

- `paper/research/CODEX_PROGRESS_2026-12-02_DEPENDENCY_FEEDBACK_QUEUED_ZH.md` (latest actual submission;
  job30000486 PENDING,oneA100<=90min/72calls,24cached drafts12exposed newTest sources;
  shared24Qwen8B critics+48raw/checked editors,primarysame8B12,officialdraft transfer secondary;
  94localtests/130custody/72real tokenizer templates passed,max3107/3052input,0training/API;
  pre-submit completion addendum5tests fixes invoked-cost and exact collected membership,oldv1 frozen;
  no new scores/SOTA,goal active;follow SAME job,terminal collect then completion_audit run,section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_ENDPOINT_SEMANTICS_ZH.md` (latest actualnewTest12 cached semantic diagnostic;
  24drafts/128unmatched endpoints weak-reviewed:11represented/58coarser/40uncertain/19unrendered,
  not19structural errors;177edge deficits partitioned,106quotes/123node+4scope witness checks;
  unique-exact assignment sensitivity62anchors only1displaced,officialEdge.336901->.341531 evaluator-only;
  v1node-only witness failure preserved,v2typed validation;21distinct tests;
  4given-role path witnesses2sources,2conditional role-blocked paths on1source,independent audit keeps barriers weak;
  0API/GPU/generation/training/livejob/SOTA,goal active;next automatic roles vs matched editing,section5)

- `paper/research/CODEX_PROGRESS_2026-12-02_REPAIR_HEADROOM_ZH.md` (latest zero-call whole-graph negative;
  16x2 cached drafts/6privileged edits/7added edges,128views384states32historical replays;
  native.5 official Edge.793231->.788943 andQwen.179121->.177988, fixed-matching same;
  11of14 valid official drafts alreadyEdge1,local satisfaction not benchmark gain;0fullgold;
  newTest12 cached24 opportunity current.336901/.347852 vsfixed-node oracle.491565/.470726;
  88/89 of138 referenceedges involve unmatched endpoints,not proven missing concepts;
  v1anonymous-scope failure/oldguard drift preserved,v2readonly+officialF1 adapter14tests;
  0API/GPU/training/livejob/SOTA,goal active;next actual benchmark residual audit,section5)

- `paper/research/CODEX_PROGRESS_2026-12-02_TYPED_CORRESPONDENCE_ZH.md` (latest zero-call typed-domain qualification;
  16sources/47given weak facts/110roles,14drafts+2failures,1320views/392old-node projections;
  independent164protocol+4artifact+25prior hashes and554anchors replayed,31tests;
  selected29role reassessment18supported/7unknown/4out-of-domain,not human gold;
  supported-domain coverage nodes4/labeled12/typed18 but fuzzy.3 retrieval3/5/7 of18,all exact sets0;
  no automatic matching/repair/training/SOTA gain;syntax limits documented,0GPU/API/job;section5)

- `paper/research/CODEX_PROGRESS_2026-12-02_DIRECTION_RESULTS_BINDING_ZH.md` (latest TERMINAL29989850 COMPLETED174s;
  900scores/443589prompt tokens, relative Edge.68628 vsraw.801724; calibrated.803763 fails gate;
  fixed-original node matching removes all calibrated gain; full/no-context pair24of27/22of27;
  110source-role weak reviews:56node/29nonnode/13unknown/12failed, no human gold or training;
  Test12 cached24 outputs explicit .3/.5 replay,34tests;20PNG/48panels,3viewed;0newAPI/train/job;
  stop direction scaleup, typed candidate domain next; no live job/SOTA,goal active;section9)

- `paper/research/CODEX_PROGRESS_2026-12-02_BASELINE_DECISION_ZH.md` (latest zero-call route decision;
  same29989850 still PENDING, no new submission/scores; explicit-threshold metric helper6tests passed;
  Test7043 entry audit found24 real historical outputs on12 exposed sources, not full benchmark;
  stop same-pool selector/direction-only scaleup; automatic correspondence plus missing-relation coverage
  remains unproven candidate, require strong-control gains before training; goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_AUTOMATIC_DIRECTION_CONTROL_ZH.md` (latest actual job29989850 PENDING Priority;
  v2 oneA100<=20min/900prefills,49tests/realCPUtoken gate; v1CPU678 only,not submitted;
  zero-text role sortedness predicts old74of74: withdraw semantic attribution of old26of27,not old scores;
  canonical bindings+3label rotations+empty-context controls;76of134edges/9of12sources,full12 retained;
  independent weak review152claims:25pairs no supported candidate,7both supported,2reverse repairs;not human gold;
  all28 sources dot3,0newTest paper overlap;development not official heldout,0API/train,no new scores/SOTA;
  follow SAME job/terminal collect and audits section8;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_ROLE_SCORE_RESULTS_ZH.md` (latest TERMINAL29989078 COMPLETED77s;
  Qwen8B148prefills/64020tokens/0generation/train/API; weak-role full47of74/1of27pairs,excerpt53of74/6pairs;
  posthoc cached relative margins26of27 both views,manual one-positive/one-negative pairing NOT classifier/SOTA;
  ordinary paper-group scalar calibration62of74/21pairs and65of74/22pairs,8CPUfits; strong control not new algorithm;
  307collection hashes/148token-choice replays; no live job; section6 relative evidence+automatic correspondence controls next;
  prior grounding queued snapshot historical,goal active/no graph quality efficacy)

- `paper/research/CODEX_PROGRESS_2026-12-02_GROUNDING_CONTROL_QUEUED_ZH.md` (latest actual job29989078 PENDING Priority;
  oneA100<=30min/148short score forwards,Qwen3-8B,0API/train/generation; follow SAME job,section7;
  v1 CPU BatchEncoding mismatch retained,v2 mapping-only,148real token controls,max761,29tests;
  train16/47facts110roles151spans; matched CPU literal/given56of74 both,15vs18pairs,11fix11damage;
  independent16metrics replay,8CPUfits; conditional carrier4of16sources/16variants/16pydot/32renders;
  source13 excluded transport-vs-interaction ambiguity;48localtests,0newmodel scores/noSOTA;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_ROLE_CONTROL_ZH.md` (latest CPU weak-role controls;
  16train-role papers/47facts/27negative contrasts/74rows/20absent contrasts; agent cross-review NOT human gold;
  4paper-group folds,17tests; type/count controls0of27pairs,description-position54of74/14of27pairs;
  20errors17lexical-abstentions,not proof of novel reasoning; no representation-invariance cases;
  v1 sparse-index failure0fits retained,dense-v2 24CV+1smoke CPUfits; independent80metrics replay;
  0neural/GPU/API/model calls,noSOTA;stop blind neural expansion,section7 controlled correspondence next;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_ROLE_EDIT_ZH.md` (latest zero-model fixed-binding intervention;
  12sources x3arms36slots,01/10 edited05abstained;rawEdge.801724/add.814496/conditional-delete.812169;
  1win1loss10ties,CIcross0;01 .620690->.888889,10mask deletion requires operation-label assumption;
  blind-to-score agent provenance rejects unconditional mask deletion;posthoc conservative cached.816498 NOT confirmation;
  30tests/33native+pydot deltas/36metrics/108probes;15unique PNGs/36panels/2visual reviews;
  no newmethod/training/SOTA;originalv1 preserved,latent probe/cost/count issues documented;
  0GPU/API/generation,no live job;section7 local partial-role supervision and matched SFT controls next;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_SOURCE_REQUIREMENTS_ZH.md` (latest new12 source controls terminal;
  official29988133 COMPLETED151s/12EOS3434tokens,11valid Edge.801724;syntax unchanged;
  requirements29988130 COMPLETED1035s/7EOS5timeout26478tokens,2source-schema-valid,0API/training/retry;
  51partial-anchor agent review17represented13partial3conflict13ambiguous5invalid,NOT human gold;
  requirements137EOS items77supported43unsupported17unresolved;posthoc strict0of12,not preregistered metric;
  3whole-supported executable full anchors,not6scope-subassertion matches;stop verbose extraction scaleup;
  59collection hashes/24token replays/91paths35nonpaths6cycles checked;v1 metric andEOS-audit bugs retained;
  34renders+2failure panels/3PNG self-review,CSV+TeX development-only;no newmethod/SOTA;
  next source-role and representation/change learning candidate needs valid targets and oracle-edit ceiling;
  no live GPU;section6-8 matched controls before training;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_CATALOG_QUERY_ZH.md` (latest actual8B catalog control terminal;
  job29987820 COMPLETED112s,10EOS/789tokens->16executions,0API/training/retry;
  raw10of14 vsgraph-query11of14,completepairs4of6 both;faithful8states/4groups,not newsource/SOTA;
  Core/Demo wrong representation,cluster wrong carrier,attention wrong granularity;stop blind-catalog scaleup;
  27query+22source tests,28protocol+32collection hashes/10token replay;v1CPU-only sorting sidechannel retained;
  12new local-disjoint sources frozen after10464paper exclusions,9386input+4artifact hashes;
  no new-source predictions/requirements/training;not officialheldout/license authorization;
  no live GPU;section5-6 source-only requirement coverage before next matched E2E;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_RELATION_QUERY_ZH.md` (latest actual8B query-control terminal;
  job29987532 COMPLETED123s,16EOS/1364tokens,0API/training/retry; same16context vs cached direct/tool;
  raw11of14 vs9of14,completepairs4of6 vs1of6,4wins1loss1tie;12execute incl1abstention,4invalid;
  independent public-only semantic review faithful7/16,3faithful completepairs,not newsource/SOTA;
  23tests/21protocol+43collection hashes/16prompt+output replay; ordinary parsing+execution NOT novelty;
  no live job; section5 topology-blind typed requirement/binding strong control BEFORE learning,
  do not repeat same16prompt or promote accidental truth to faithful checking;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_RELATION_RECOGNITION_ZH.md` (latest actual8B recognition terminal;
  job29986925 COMPLETED193s,32EOS/3175tokens; DOT/tool both9of14labels,1of6completepairs,2of2edge-label cases;
  16verdicts identical,tool references exist9->11of16 but no judgment gain;2uncertain unscored;
  explicit nonexistent-edge and path/reason contradictions,not automatic discovery or SOTA;
  29tests/32prompt+output token replay/74collection hashes; samewriter not canonical-order control;
  0API/training/retry,no live job; section5 reuse oldGROUNDING24 stronger lexical+execution baseline,
  do not call binding+execution novel or repeat old32prompts;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_PARTIAL_TEACHERS_ZH.md` (latest classical partial-repair control;
  6reviewed obligations met by7ordinary added edges/14protected clauses/14proposed-subset states;
  NOT full semantic repair or model efficacy,all6notSFTapproved;implicit/blank labels resolved via dot_json;
  10tests,0GPU/API/training;old102-pair actionSFT was16/16noop,do not repeat unchanged;
  bounded M3 SFT4payload probe is image+instruction to code,not before-code pairs,license unknown;
  next section4: representation/change controls before training;goal incomplete)

- `paper/research/CODEX_PROGRESS_2026-12-02_PARTIAL_SUPERVISION_ZH.md` (latest zero-call supervision audit;
  Nov19 localization already helped3/4local cases without whole-graph gain,do not repeat as new hypothesis;
  existing16training sources/32draft slots/53partial clauses/71quotes; official29pass8fail16unknown,
  Qwen41pass5fail7unknown,NOT model ranking;13alerts reviewed:6partial error obligations,7deferred;
  node-vs-edge/operation-output representation confounds;0fullgold/repairtargets/training/API/GPU;
  38tests/34input9dependency hashes/101replays,v1 preserved,v2same counts;implicit-label abstention remains;
  next section7: vetted representation-invariance and relation-change supervision vs strong controls,
  not new Transformer efficacy or SOTA;goal active)

- `paper/research/CODEX_PROGRESS_2026-12-02_STRONG_EDITOR_RESULTS_ZH.md` (latest actual paired-editor terminal;
  job29984472 COMPLETED325s,24slots/23EOS/6316tokens; sameQwen8B rewrite Edge.809259/object.811111
  below draft.827778/syntax-only.876558; primaryCI crosses0,stop unchanged prompt/interface scaling;
  object9noop/1harmful transaction/2invalid,0whole replacement; six quote-recovery replays no mean gain;
  label-only ?->Fusion lowers officialEdge without topology damage; actual background path loss separately verified;
  v1CPU BatchEncoding failure preserved,v2 43tests/24token gates before submit,33hash/72metric replays;
  60panel gallery57renders/3PNG selfreview,4partial text witnesses,unknown official training membership;
  0API/download/training,no live GPU; next section7,not old24 prompt rerun or SOTA claim)

- `paper/research/CODEX_PROGRESS_2026-12-02_FRESH_OFFICIAL_RESULTS_ZH.md` (latest actual strong-draft terminal;
  job29984224 COMPLETED187s,12EOS/11parsed/4276tokens,official Edge.827778 Node.866683 on local-new12;
  unknown official training membership,not heldout/SOTA;23remotehash/12token+metric replays;
  initial fixture binding failure and early submission retained,16v2+26edit tests pass,not pristine qualification;
  24shared editor prompts frozen before scores,editor NOT submitted/trained;46render files3PNG selfreview;
  0API/download/training,no live GPU;reuse old object interface,not novel;next section7)

- `paper/research/CODEX_PROGRESS_2026-12-02_OFFICIAL_RESIDUAL_ZH.md` (latest zero-call semantic decision audit;
  60cached slots/119input hashes/8tests,our four-candidate Edge oracle.375705 <official.796296;
  retrospective parse-only native fallback.833711/coupled.846296,not deployed or heldout gains;
  6partial source-path witnesses/5sources:05+09 actual omissions,06+07+11 reference conflicts,positive control retained;
  stop weak-pool selector/old memory/order scaling;candidate source-conditioned local graph edits UNIMPLEMENTED/unproven;
  cross-backbone/old flag-gate failure retained,0API/GPU/newpredictions,allterminal;next section5)

- `paper/research/CODEX_PROGRESS_2026-12-02_STRUCTURAL_ORDER_RESULTS_ZH.md` (latest actual order intervention terminal;
  all11residuals243ELK/4705text measurements,FREE/SIDE1pass->classic54/64;fixed/single/pair0extra,
  case24 native reorder gain NOT proposed-method;56 single1..2cross,pair2..3,stop reversal scaleup;
  independent243layouts/3813sizes/9626incidences/5768orders+243scores,183duplicate states byteconsistent;
  9layout final fixture,77panels154loads5PNG selfreview,TeX uncompiled,0API/GPU/allterminal;
  no new mechanism/SOTA;next audit official semantic failure and matched main-table evidence,not another port search;section7)

- `paper/research/CODEX_PROGRESS_2026-12-02_MEASURED_RESIDUAL_RESULTS_ZH.md` (latest calibrated residual control;
  all64/896states/241SVG3676texts remeasured,old fixed guard52->53 is metric correction NOT gain;
  all11residuals x3directions=33ELK,0newqualified,0API/GPU;56 same e16/e20 crossing in4directions;
  independent274SVG/4276boxes/896+33slots/33source replays,5tests,47panels94loads5PNG selfreview;
  style gaps/nonplanarity/compound support/nearparallel separated;no algorithm/SOTA,allterminal;
  stop direction/old selector scaling;next same-domain structural decision control before learning;section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_NATIVE_LABEL_FACTORIAL_ZH.md` (latest fair ELK label control;
  same exposed64,13label sources/59labels,13newELK/52exports/0API/GPU;four arms post34/33/34/33,
  none adds to old classicguard52;old13 outputs byte-exact,26fixed-layout pairs/104quality/236label replays;
  native25 apparent loss is static-text-width false alarm:browser gaps~5 vsestimatedcollision;
  all52 outputs:3 static-only label-route flags,49 neither;frozen scores NOT replaced;
  256panels512browser loads,6PNG selfreview,9fixture checks;allterminal,no new method/SOTA;
  stop label selector scaleup;next independent real-geometry residual calibration for ALL controls,then structural intervention gate;section7)

- `paper/research/CODEX_PROGRESS_2026-12-02_CLASSICAL64_RESULTS_ZH.md` (latest fresh64 classical confirmation;
  64ELK/120Wue calls,0API/GPU;full qualification original34,Constrained_owner39,Full_owner46,guarded52;
  Full18wins6losses,+18.75pp CI[4.69,32.81],classical improvement NOT proposed-method/SOTA;
  three-background oracle52 equalsguarded:no quality-selector headroom;13label sources original7/Fullowner3;
  12common failures mixadapter/text/nonplanarity,notall search;41tests/183output/157label/119native replays;
  256panels247images494browser loads,6PNG selfreview; allterminal,semantic main table incomplete;
  stop old search/memory scaleup;next fair integrated-rich-primitive classical control before any learning;section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_LABEL_CONTROL_RESULTS_ZH.md` (latest classical label/attachment controls;
  same24 sources3backgrounds,69inputs138outputs perstage,0native/API/GPU;
  collision-only coordinate/MILP geometry16/18/19,all69energy ties;Full proximity17 despitegeometry19;
  04label3 wrong proximity has6alreadyavailable clean slots:objective gap notsearch;second frozen ownerfilter16/18/19 geometry+proximity;
  bothsolvers tied,no learning/SOTA;19tests,2x138output/108label browser replays,6PNG selfreview;
  final96panels192browser loads,XML attributes preserved exceptlabelxy,notwholefilebyteidentity;
  stop same24 selector/solver expansion;next source-isolated broader strong-control assessment;section6)

- `paper/research/CODEX_PROGRESS_2026-12-02_WUE_RICH_RESULTS_ZH.md` (latest official rich-source comparison;
  same24 exposed sources: original/fixedLP/jointLP16qualified,Constrained18,Full18;Fullreturned19 but07stylegap;
  Constrained2wins0loss/Full3wins1loss,not significant/SOTA;classic solves06/21 without port movement;
  v1zero-terminal selfloop retained3fixture calls,v2reuses qualification69calls;NoNudging208half-length vertical paths;
  25tests,independent2759hash/69decode/46exports,79PNG120panels240browser loads8PNG selfreview;
  label transport04/10 failures are ours+native composite,not proof official label algorithm fails;
  posthoc guarded Full19/24 diagnostic only;stop unchanged LP/memory expansion,next label-aware strong control;
  72native total0API/GPU/no live job;semantic SOTA incomplete,goal active;section6-7)

- `paper/research/CODEX_PROGRESS_2026-12-02_FRESH_COUPLED_RESULTS_ZH.md` (latest prospective local-source confirmation;
  24new sources96slots,allarms qualified16/24 returned17/24,no newstrict;fixed warnings33 vsjoint18 on3sources,p=.25;
  legacy/distance byteidentical;7remaining near events shareterminalnode,02nonplanar,notglobalimpossibility;
  07dottedstyleloss/16containersunsupported retained;41tests144primal72SVG96returns,independent10966hash;
  33PNG120panels240browser loads8PNG selfreview;24ELK+3officialWue,0API/GPU/no live job;
  Wue richbox-route fixture FullNudging growsbox/movesports,10checks3SVG replay,notbenchmarkefficacy;
  stop unchanged fixed-topology expansion;next fair richnative/common-domain comparison before learning;section7-8)

- `paper/research/CODEX_PROGRESS_2026-12-01_COUPLED_TRANSLATION_RESULTS_ZH.md` (latest classical constraint/translation factorial;
  fixed/joint x legacy/distance on24 exposed sources96slots,10actual+12passthrough perarm;0API/GPU/native;
  v1scope-preflight failure before0LP retained,v2wrapper only;30tests,240primal/120SVG/92scored returns;
  qualified14/17/15/17,returned15/18/16/18;three strict fixes01/02/11 needNO node movement;
  source15joint near5to0 butcross6,nonewstrict overcorrected fixed control;not novelty/SOTA;
  unsupported00/03/18 retained,03strict fallback explains old14vs15;all24oldcontrol metric parity;
  independent918protocol147custody;36PNG120panels240browser loads7PNG selfreview;no live job;
  adopt corrected classical backend,require unseen confirmation/richWue comparison before learned escalation;section7-8)

- `paper/research/CODEX_PROGRESS_2026-12-01_RICH_LAYOUT_RESULTS_ZH.md` (latest rich-glyph global control;
  all7 supported exposed DOWN residuals/four arms; original positions already ELK,not node-only causal ablation;
  7ELK14libavoid plus10qualification calls; 10parser false rejects then10LP micro-segment rejects preserved;
  symmetric cached exact-reader/1e-7 direction recovery,0newnative/API/GPU;27LP complete/28slots,23fixed terminal failure;
  original/ELK/fixed/exclusive qualifiedstrict all0/7,warnings32/37/44/47;no layout gain/global ceiling/SOTA;
  24tests,162primal/81LP/28return replay,independent1049protocol/221custody/1076endpoints;
  final33PNG82panels164browser loads; estimated label boxes,area/whitespace limits;no live job;
  stop unchanged selector/evolution expansion; upstream discrete-structure intervention remains hypothesis;
  rich Wue and same-backbone semantic/SOTA comparisons incomplete;section8 resume)

- `paper/research/CODEX_PROGRESS_2026-12-01_INSIDE_PIN_BASELINE_RESULTS_ZH.md` (latest corrected strong baseline;
  insideOffset1 faithful glyph endpoint replacement/retrace checks;27tests/6native fixtures/2cached projections;
  192slots/129native/128exports vs105old;DOWN qualified original/fixed/shared/exclusive14/13/11/11,RIGHT3/5/5/5;
  final arrows4/22 unchanged,local raw gains can add crossings;not free-port uselessness or new method/SOTA;
  192returns/2061edges/612primal/345LP replay,independent17126pins/4164ends;170PNG/736browser loads;
  primary residual10=3unsupported+6planar+1nonplanar,old scores unchanged;0API/GPU/no live job;
  next same-natural-source global-layout capability and upstream intervention ceiling,not same-port expansion;section6)

- `paper/research/CODEX_PROGRESS_2026-12-01_PIN_INSIDE_DIAGNOSTIC_ZH.md` (latest bounded native diagnostic;
  v1 compile syntax failure retained, separate v2 build21.77s/4CPU calls0.399s/0API/GPU;
  offset0 exact old pin/display parity;00RIGHT route22/22 vs display14/22,offset1 both22/22;
  debug validity is endpoint-only:8terminal retraces simplify to invalid display,not clean-route/nudging claim;
  21DOWN route/display23/36 with13dummy fallback,offset1 both36/36;
  1028frozen hashes/full116route count checked;pin positions changed,no SVG/strict/SOTA claim;
  next faithful glyph export contract then upstream intervention ceiling,not unchanged training;section5)

- `paper/research/CODEX_PROGRESS_2026-12-01_NATIVE_PIN_RESULTS_ZH.md` (latest actual strong native pin control;
  24exposed sources x2directions x4arms192slots/129native calls,105exported/24rejected raw kept;
  qualified DOWN original/fixed/shared/exclusive14/9/11/11,RIGHT3/4/5/5;final arrows unchanged4/22;
  fixed has tangent pin failures and center-dummy fallback,not fair causal evidence of free-port superiority;
  192returns/1621edges/536primal/309LP states replayed,17126pins/4164ends and43same free domains verified;
  7tests/12native fixtures,147PNG/690section loads,0API/GPU/no SOTA/no live job;
  next bounded2-request route/display/insideOffset diagnostic before any training or full rerun,section6)

- `paper/research/CODEX_PROGRESS_2026-12-01_NATIVE_ROUTER_DECISION_ZH.md` (latest baseline-driven decision;
  location x arity60trials audited,conflict-pair and conflict-single-plateau both50warnings/20arrows,all0strict;
  official libavoid compiled,48scenes x3arms x2frozen CPU batches,288slots/172native outputs replayed;
  qualified DOWN original/default/clearance14/11/12 of24,RIGHT3/5/6;extra penalties not stable gain;
  fixed-endpoint invariant8scenes/7sources,not all-layout infeasibility;stop unchanged joint-port/neural scaling;
  galleries2x278panels x2widths section-decoded,simultaneous v1 failure retained,0API/GPU/no SOTA;
  candidate future-feasibility supervision unproven;next section7 intervention ceiling before training)

- `paper/research/CODEX_PROGRESS_2026-12-01_CONFLICT_PAIR_RESULTS_ZH.md` (latest audited CPU readout;
  48trials/4exposed sources/3seeds,1036queries/1006candidates/6010primal/48returns replayed;
  warnings single60/plateau60/random56/conflict48,all0strict;2sources improve/1tie/1worse vsrandom;
  location-vs-edit-arity confound remains,need matched conflict-single control before promotion;
  minimum-size24cached native outputs all qualify,22old SVG/PNG/metrics identical,976native edges;
  Wue/dot/ELK/constrained crossings163/192/164/163,not PrimMorph gain;24tests/76PNG/152loads;
  0new search/native/API/GPU,no live process,no SOTA;next section4)

- `paper/research/CODEX_PROGRESS_2026-12-01_BASELINE_STATUS_ZH.md` (latest user baseline-status response;
  prior CPU conflict-pair search collected exit0,48trials/4exposed sources/3seeds;
  preliminary warnings single60/plateau60/random56/conflict48,all0strict;independent audit pending;
  no new experiment/API/GPU,no live process,no SOTA;next audit then minimum-size replay)

- `paper/research/CODEX_PROGRESS_2026-12-01_NATIVE_BASELINE_RESULTS_ZH.md` (latest actual strong-backend qualification;
  6exposed GLaDOS strata xWue/dot/ELK18CPU calls plus separately frozen6Constrained,all24native exit0;
  exact-parser symmetric replay22qualified/2real size failures,19old complete pixels+metrics identical;
  common4 crossings Wue54/dot66/ELK52/constrained54,all0strict;5/6 nonplanar witnesses,density intrinsic;
  near-collinear parser false-diagonal bug versioned,old failed audit retained;22tests/847edge replay/44browser loads;
  node-size and flow-direction tradeoffs,not SOTA/PrimMorph gain;34.442native seconds/0API/GPU,no live job;
  next minimum-size symmetric replay then matched constraint-aware edit controls,section7)

- `paper/research/CODEX_PROGRESS_2026-12-01_WUE_BASELINE_CONTRACT_ZH.md` (latest baseline status/runtime audit;
  official Wue core577b202 recovered via separate CLI bridge;4CPU runs/2exposed sources,0API/GPU;
  180historical SVG/6810directions already correct;reverse controls expose28 wrong legacy directions,56/56 corrected;
  lossless path/polyline38replays/38pixel-identical,historical selected strict6/30,current0/4 unchanged crossings;
  39+116custody files unchanged/10tests;independent geometry replay and visual review pending;
  not all baselines complete,no SOTA;next matched strong-backend and conflict-pair controls,section5)

- `paper/research/CODEX_PROGRESS_2026-12-01_LOCAL_PORT_SEARCH_ZH.md` (latest terminal local/evolution controls;
  4exposed sources x4arms x3seeds48trials,all0strict;warnings single60/two52/portDE59/mixed51,arrows23/22/22/24;
  1037calls/5456primal/2734LP-SVG/915candidate/48return audit,30timeout80invalid retained;
  posthoc08 two-edge both removes1cluster,each alone0gain,nearparallel remains;not universal minimum support;
  25tests,52PNG/104browser loads,3agent visual checks;386.031s plus audit,0API/GPU/no live job;
  WueOrtho historical artifacts found,correct prior never-run wording;not native provenance/current-score proof;
  no stable mechanism/RSI/SOTA;next classical-backend audit and matched conflict-pair vs random/plateau control,section7)

- `paper/research/CODEX_PROGRESS_2026-12-01_PORT_PROJECTION_ZH.md` (latest terminal action projection;
  fixed ports xmotion/via keep/remove,4exposed sources/16actions/64slots;ports-only1/16 safeaccepted,all0strict;
  00/action2 arrows2->1/nearparallel5->4,one edge ports;full invalid,each single removal still unsafe;
  64genome/14baseline byte-parity/27unchanged-pair/366primal/183LP-SVG/61candidate/64return checks;
  22tests,77PNG/154browser loads,3agent visual checks;0API/GPU/no live job,no stable mechanism/SOTA;
  next strong minimal port-edit search vs mixed evolution with common backend/budget,section7)

- `paper/research/CODEX_PROGRESS_2026-12-01_RESERVED_ESCAPE_ZH.md` (latest terminal reservation/order negative;
  same16 actions/4exposed sources x4arms,64slots,all0/16 safeaccepted/newstrict,8invalid retained;
  crossings forward15->11/reverse12->9 but detour/bends/canvas regress;5/14 outputs changed per reservation toggle;
  locked-escape witness only00/action2 invalid,not explanation for completed residuals;
  244trace/14old-byte-parity/336primal/168LP-SVG/56candidate/64return audit,19tests,72PNG/144browser loads;
  0API/GPU/no live job,no evolution/RSI/SOTA;next fixed-port motion/via projection control,section7)

- `paper/research/CODEX_PROGRESS_2026-12-01_FIXED_COMPILER_ZH.md` (latest terminal compiler factorial negative;
  4 exposed sources/16 fixed actions x5 compilers,80slots,all0/16 accepted/newstrict;
  common14 clearance removes border warnings but occupancy adds detours/bends,4invalid retained;
  15 remaining crossings:14 first/last segment,only8 on mandatory escape,1 locked-obstacle action witness;
  456primal/228LP-SVG/76candidate/80return audit,15tests,92PNG/184browser loads,3agent visual checks;
  0API/GPU/no live job,no evolution/RSI/SOTA;next reserve terminal escapes and paired blocker release,section7)

- `paper/research/CODEX_PROGRESS_2026-12-01_HYBRID_EVOLUTION_ZH.md` (latest terminal hybrid negative;
  four exposed RIGHT arrow residuals x4arms x3seeds,48trials,all0/4 newstrict;
  same-query warnings DE64/random62/conflict68 vsLP72,conflict post-init commits0;
  72arrow-improving slots but70 newcross/69 border regressions;existing compiler ignores occupied routes;
  1190calls/4376primal/2214LP-SVG/726candidate/48return audit,21tests,52PNG/104browser loads;
  0API/GPU/no live job,no mechanism/SOTA;next fixed-action 2x2 compiler control,sections6-7)

- `paper/research/CODEX_PROGRESS_2026-12-01_FRESH_SEGMENT_ZH.md` (latest new-local-source CPU confirmation;
  frozen24 sources/no old24 overlap,unchangedLP DOWN strict+projected12->15/24,RIGHT4->4/24;
  3wins/0losses posthoc p=.25,not stable/SOTA/evolution; endpoints/bends/length unchanged;
  v1 unsupported-scope abort retained,v2 full48slots,158primal/87SVG/174label/96return replays,20tests;
  96PNG/192browser loads,6agent views,TeX uncompiled;0API/GPU/no live job;
  next source-export scope fix and shared-LP discrete-release controls,sections6-7)

- `paper/research/CODEX_PROGRESS_2026-12-01_SEGMENT_SPACING_ZH.md` (latest actual CPU continuous-spacing control;
  fixed nodes/endpoints/bends/canvas:classic LP border2 strict19/24,border16 strict20/24,14+21 solved;
  seven new paths absent from all4 frozen pools,lengths unchanged;10/22 remain,not novel/SOTA/heldout;
  v1 serialization partial preserved,v2/v3 full,80primal witnesses/40SVG/15label checks/20tests;
  192PNG/384browser loads,2agent views,TeX snippet uncompiled;0API/GPU/no live job;
  next source-isolated strong-LP control then discrete-release mechanisms,sections6-7)

- `paper/research/CODEX_PROGRESS_2026-12-01_SPATIAL_EVOLUTION_ZH.md` (latest actual CPU evolutionary pilot;
  typed node/port/route genome,4arms x3seeds on4active/24exposed sources,all18/24 and0new strict;
  only count gain is10 at shared initialization,8returned slots add crossings;no mechanism/SOTA/RSI gain;
  v1 38failures preserved,v2 48trials no runtime failure,2469queries/1530SVG replays/17tests;
  120PNG/240browser loads plus4agent views,0API/GPU/no live job;next quality calibration and feasible edits+LP nudging,
  not unchanged evolutionary scaleup;sections6-7 handoff)

- `paper/research/CODEX_PROGRESS_2026-12-01_CORE_TRANSITION_EVOLUTION_ZH.md` (latest actual CPU core-transition diagnosis;
  16old-core checks:5 local strict witnesses after geometry closure,11 still finite-pool UNSAT;0full-graph gains,18/24 unchanged;
  8deletion-minimal new cores/25witnesses,134closure states/138pair exports/144loggedSVG scores+4whole rechecks,13tests;
  prior gallery120PNG/240browser loads plus4agent views;0API/GPU/no live job;
  user evolutionary/RSI direction: propose typed joint mutations and shared-action ordinary-GA/LNS controls,not implemented efficacy;
  next implement alternate paths/local motion with existing engines,section6;do not keep enumerating the same infeasible pool)

- Same-day supplement: skills audit section10 adds UCL-ERL draft workflows and AI4S experiment-suite;
  do not adopt simulated-result defaults. GeoLoom ICML2026 is adjacent geometry work, not a same-task ranked baseline;
  abstract/entrypoint review only; no installation/new experiment/API/GPU, prior raw18/24 result reconfirmed.

- `paper/research/SKILLS_NOVELTY_EXPERIMENT_AUDIT_2026-12-01_ZH.md` (latest user-requested skills/novelty/experiment audit;
  ARS local0.1.24 vs upstream3.24.5+codex.1; no installation/API/GPU/new experiment;
  VISTA EMNLP2026 direct neighbor,SciFlow ACL2026,GeoSVG-RL preprint; no verified algorithm/SOTA gain;
  prior continued-port CPU audit terminal:all4arms18/24,9564queries/9563unary/576SVG/12UNSAT checked;
  P0 domain-vs-selection controls before heldout/VISTA/E2E;120-source and model matrix are proposals not frozen runs;
  prior continuation gallery/round handoff still pending;section8 next steps)
- `paper/research/CODEX_PROGRESS_2026-12-01_GROUPED_CONFLICT_ZH.md` (latest online conflict controls;
  capped64 core point16/grouped18,wall20 all six arms18/24:quality advantage disappears;
  wall core seconds48.93/30.35/29.05,all57.67/40.02/41.61;four residual pools UNSAT,all24simple-planar;
  two batches2742scores/686newSVG/4511pair witnesses/72traces audited,336PNG/672browser loads/26tests;
  v1audit unknown preserved,v2arc checker confirms;two point22 deadline overruns retained,0GPU/API/no live job;
  efficiency signal only,not SOTA;next strong eager/propagation controls or proof-guided domain expansion,section5)
- `paper/research/CODEX_PROGRESS_2026-12-01_SMALL_SHELL_ZH.md` (latest negative classical control;
  core lazy/shell16/16,all18/18 of24exposed;lower-bound scan costs more,12511queries/8complete+4partial;
  13589scores/1735newSVG+11374reused/1747pair witnesses/24traces/8unsat independently checked;
  120PNG/240browser loads/18tests;crossing-block prototype288groups covers888observed and3814verified pairs,
  NOT solver-integrated or speed/quality gain;0GPU/API/no live job;next point-vs-expanded-vs-grouped constraints,section5)
- `paper/research/CODEX_PROGRESS_2026-12-01_PORT_EXPANSION_ZH.md` (latest zero-call domain/search controls;
  six arms on24exposed:all_joint18,others16;954frozen outputs/17382scores/13649newSVG/17676new unary/1251pair witnesses audited;
  14arm infeasibilities independently checked,24joint+12single traces,318route metadata;168PNG/336browser loads,15tests;
  successes12/19 map exactly into core pools,4440zero/one-edit states invalid,core64rounds still1-edit vs all2-edit;
  not core-policy gain/SOTA;0GPU/API/no live job; next certified small-shell bounds/constraint propagation controls,section5)
- `paper/research/CODEX_PROGRESS_2026-12-01_FINITE_DOMAIN_ZH.md` (latest zero-call finite-pool diagnosis;
  24 exposed:15 already strict/09 feasible/6 pool-infeasible/04 static text false-positive/03 unsupported;strict16 unchanged;
  3100 unary exports/169 endpoint cuts/99 pair witnesses/69 full SVG/1295 route metadata independently replayed;
  six deletion-minimal cores2-6 routes,3615 exhaustive combinations;10 six heads capacity5 in fixed pool;
  43tests/48PNG/96browser loads,initial audit path mismatch retained then v2 passed;0GPU/API/no live job;
  not SOTA, next reuse existing capacity ports for core-vs-generic domain expansion,section6)
- `paper/research/CODEX_PROGRESS_2026-12-01_CROSSING_AND_ORDER_ZH.md` (latest zero-call audited controls;
  corrected crossing/ellipse contract: native13/full14/cached15/plateau16 of24 exposed,33527scores/26164SVG audited;
  four continuation orders all16/24,87621scores/6559new+22486reused full states/32traces verified;
  displaced conflict09 queries285vsplain4482 but no overall quality gain,10 gain before ordering;
  09 finite-support2 adds3bends/1.46%length,40tests,216PNG/432browser loads;0GPU/API/no live job;
  abstract/experiments calibrated,not SOTA; next finite-domain feasibility vs candidate expansion,section6)
- `paper/research/CODEX_PROGRESS_2026-12-01_SHAPE_AND_CLASSICAL_ZH.md` (latest zero-call natural-source controls;
  ellipse28false flags removed symmetrically/strict unchanged13vs6,48browser text checks;
  single/plateau both13->16strict on24dev,8count gains,2860scores/1524SVG/18traces/342routes audited;
  proper-crossing sources1->6,newlystrict08/21 exploit near-node24px exemption,not readable gain/SOTA;
  36tests,72PNG/144browser loads,22candidate-normal bug retained,0GPU/API/no live job;section6 next)
- `paper/research/CODEX_PROGRESS_2026-12-01_FRESH_SPATIAL_ZH.md` (latest new local development baseline;
  7805metadata/9553paper exclusions,24sources frozen before parsing,48native renders allcomplete;
  DOWN strict13/24 RIGHT6/24,visible relation23each,no new method/SOTA;
  28direction flags across9sources are outward under independent affine-ellipse probe;old scores preserved;
  435artifact/1655source hashes,41tests,4PNG inspected,0GPU/API;shape-aware evaluation and strong search next,section6)
- `paper/research/CODEX_PROGRESS_2026-12-01_PAIR_OPPORTUNITY_ZH.md` (latest offline pair audit and NeurIPS update;
  15exposed/14pools, all single minima certified,3pair orders each1count gain/strict7 unchanged;
  50107scores/16917SVG/448metadata/56traces audited,29tests,3PNG inspected,0GPU/API;
  12wins from1source/3variablepairs,all zero direct pressure,8 neutral-step accessible;
  posthoc plateau matches gain,not equal-wallclock evidence; no joint exclusivity/SOTA;section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-12-01_SHARING_CONTRACT_ZH.md` (latest offline symmetric contract result;
  15sources14pools,old strict8->overlay7,new full/cached both7 with4count gains,no new strict success;
  3272scores/1602SVG/84symmetric outputs/28traces/224routes replay,19tests/61artifact hashes;
  07 near-coincidence avoided,08 warnings28->18 but8round cap not local minimum;
  audit tuple/list failure retained then review_v2 passes,4PNG inspected,0GPU/API;section6 handoff)
- `paper/research/NEURIPS_DECISION_2026-12-01_ZH.md` (latest research review only;
  three isolated reviews frozen, current manuscript/results and primary sources checked,07PNG reviewed;
  workload substantial but distinctive mechanism/generalization not established; contract and strong-control gates;
  sharing overlay files exist but result directory absent,not executed evidence;0newGPU/API/experiments;
  no manuscript/frozen-output edits, goal not achieved;section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-12-01_INCREMENTAL_QUALITY_ZH.md` (latest complete offline quality controls;
  fixed15/14available,3arms10s,600parity+4949score/1666SVG replay,42traces/336metadata,27tests;
  full/uncached/cached14.499/13.008/1.984s,all4gains and rawstrict8/15; cached08 warnings28->16;
  visual/exemption audit shows07 and08 new undeclared near-coincident sharing;07 rawstrict gain not visual validity;
  72artifact hashes,2PNG inspected,0GPU/API; versioned legal-sharing contract next,section5)
- `paper/research/CODEX_PROGRESS_2026-12-01_OBJECTIVE_PLATEAU_ZH.md` (latest offline factorial and diagnosis;
  15sources/14pools,1194new paths/2867parity,6arms; only expanded-joint gains1 but uses0new paths/Eflat;
  old-pool full-verifier362single edits reveal54improvements on4sources,33Eflat/21Eworse,strict still7/15;
  98SVG/672choices plus362counterfactual replay,192artifact hashes/18tests/5PNG inspected,0GPU/API;
  no joint-necessity/coverage/SOTA claim; objective-aligned incremental control next,section5)
- `paper/research/CODEX_PROGRESS_2026-11-30_ROUTE_CERTIFICATE_ZH.md` (latest same-pool constraint result;
  all15/14domains,1673candidate predicate parity,474retained,42SVG/224choice replay,64artifact hashes;
  strict7/15 both,accepted gains0; case08 filtered domain infeasible for E<=7,not globally impossible;
  15tests,audit JSON type failure preserved/review_v2 recovered;0GPU/API;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_MINIMUM_SUPPORT_ZH.md` (latest zero-call mechanism diagnostic;
  all15 exposed/14cached pools,1673single-coordinate checks,13finite proxy optima,1joint witness8->7;
  support2..12 not exact,12changed routes create8border warnings,strict remains false;10tests/2PNG review;
  source custody matched,not SOTA/new learning; stop proxy-positive training,0GPU/API;section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_DETERMINISTIC_FULL_RESULTS_ZH.md` (latest terminal negative;
  29887851 COMPLETED24:11,64outputs16043tokens/146hashes replayed; full plain256loss/64gradient-update match;
  pairedEdge.32010 vsbase.32810,all paired CIs cross0,gate false;75renders+5failure slots,dev15 partial review;
  SVGv5 same196files/198slots strict direct10/ours79,3text-only parser limits;0newGPU/API;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_NONEMPTY_AUDIT_ZH.md` (latest spatial evidence correction;
  196SVG/198slots replayed,2blank predictions old geometry96->nonempty94/99,95percent gate fails;
  current strict81->nonempty79/99,18warnings cases,baseline parser limits;450controls=9topologies,
  hard gate420rejections but0final gain;19tests,TeX corrected/uncompiled,old outputs preserved;
  same29887851 RUNNING16:43,no newGPU/API;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_DETERMINISTIC_FULL_RUNNING_ZH.md` (latest actual runtime-control job;
  29887851 RUNNING5:42,1A100<=45min/64generations; full plain repeats512microsteps/128updates match,
  main comparison/terminal independent audit pending,not quality evidence;21local+32remote CPU tests,0API;
  three isolated NeurIPS reviews,99 historical row aggregates replayed,not rerender/human audit;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_NUMERICAL_CONTROL_ZH.md` (latest terminal numerical diagnosis;
  default29886593 COMPLETED126s,deterministic29887176 COMPLETED105s;64microsteps/16updates/0generations;
  default identical-loss repeats diverge in first gradients,strict control32/32 exact,not full-training/quality gain;
  26file hashes/64rows,19tests,4source partial review/2PNGs,0API;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_PAIR_FAILURE_DIAGNOSIS_ZH.md` (latest zero-call diagnosis;
  same-init/order plain repeat Edge .33648->.28945,first loss divergence after first update,not causally diagnosed;
  cached failure fallback paired .35258 vsbase .33390,CI crosses0,18vs16calls,not SOTA;
  9tests/48selection-cost-score replays,0newGPU/API;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_NATIVE_PAIR_RESULTS_ZH.md` (latest terminal negative;
  job29882555 COMPLETED20:16,3x64updates/64attempts/18256tokens/142hashes replayed;
  pairedEdge.30782 vsadditive.30375/base.33390,gate false,stop unchanged scaleup;
  75renders+5failure slots,21tests,novelty audit;0newGPU/API;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-30_NATIVE_PAIR_QUEUED_ZH.md` (latest actual submission;
  SSH restored, frozen verify and remote27 CPU tests passed,19local tests;
  job29882555 PENDING Priority,1A100<=120min/64generations,0API/download/retry;
  no new quality scores; follow SAME job,terminal collect/audit,section4;
  one-week plan: `paper/research/ONE_WEEK_EXECUTION_2026-11-30_ZH.md`)
- `paper/research/CODEX_PROGRESS_2026-11-24_CONNECTION_BLOCKED_ZH.md` (latest blocked audit;
  sameSnelliusTCP timeout across3 consecutive rounds,explicitIPv4 alsoexit255;no stage/submit/newjob;
  frozen bundle verified,no local CUDA training substitute under existing budget;0GPU/API;
  await connection/VPN/authorizedSSH endpoint,goal not complete;section3 resume)
- `paper/research/CODEX_PROGRESS_2026-11-24_NATIVE_PAIR_AUDIT_READY_ZH.md` (latest zero-GPU verification prep;
  independent training/token/64-score audit and completion-quality-cost analysis frozen before submission;
  19local tests/64old outputs16516tokens replayed,not pair-model evidence;two furtherSSH timeouts;
  no stage/submission/newGPU/API,connection question pending;section4 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-24_NATIVE_PAIR_READY_ZH.md` (latest local freeze;
  internal evidence/object pair-value block vs equal-parameter additive control,22 remoteCPU+9local tests;
  144 prompt spans/128 packs/161bundle files/18metric deps checked;four arms64slots prepared;
  twoSSH read-only timeouts,no stage/submission/newGPU/API,no efficacy claim;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-24_SCALE_RESULTS_ZH.md` (latest terminal;
  job29650909 COMPLETED21:09,64 outputs/16516tokens replayed;128x2 Edge.33648 vsbase.33118,
  128x8 .31746/512x2 .28653;all paired intervals cross0,no stable gain/SOTA;
  77renders+3failure slots,80-panel gallery/TeX/paired figures,24tests;no newGPU/API;section7)
- `paper/research/CODEX_PROGRESS_2026-11-24_SCALE_AUDIT_READY_ZH.md` (latest verified live job;
  same29650909 RUNNING6:44;128x2/128x8 checkpoints complete,512 run192/256updates,0responses at observation;
  terminal-only collector/independent trace+metric auditor/completion-quality analysis implemented;
  16tests passed,analysis frozen before score access;0newGPU/API,no efficacy claim;section4)
- `paper/research/CODEX_PROGRESS_2026-11-24_SCALE_CONTROL_ZH.md` (latest active ordinary-SFT control;
  job29650909 RUNNING,oneA100<=120min/64calls;128x2/128x8/512x2+base,not new architecture/SOTA;
  nested512/384 additions,24hashes/384semantic replays/512real token controls;22local+10remote tests;
  fixed24 training text-DOT reviews complete,2 preparation failures retained,0API;section7)
- `paper/research/CODEX_PROGRESS_2026-11-24_TRAINING_EVIDENCE_ZH.md` (latest training-only audit;
  128sources/1713nodes:846literal,18range candidates,849unresolved NOT hallucinations;
  24selected/12agent text-DOT reviews,8tests/9hashes/1685spans; repeated instances and granularity conflicts;
  both old neural mechanism gates failed; no new Transformer efficacy,0GPU/API;section7)
- `paper/research/CODEX_PROGRESS_2026-11-24_ORDER_FACTORIAL_RESULTS_ZH.md` (latest terminal negative;
  job29627553 COMPLETED31:42,6matched training arms/112rollouts;E/R16/16valid but Edge.2805<base.3312,gate false;
  earlier relation availability18.0%->79.0% did not improve edge quality;247hashes/112replays/21tests;
  117renders+11timeouts,234browser image loads,170/252 reference edges with unmatched endpoints;0newGPU/API;section7)
- `paper/research/CODEX_PROGRESS_2026-11-23_REFERENCE_SENSITIVITY_ZH.md` (latest zero-call audit;
  56cached slots/28references,58hashes/24means verified;reference transport cannot explain official12 gap;
  same job29627553 RUNNING4:57,node_first_relation52/64updates,0responses;0newGPU/API,no efficacy claim;section5)
- `paper/research/CODEX_PROGRESS_2026-11-23_ORDER_FACTORIAL_QUEUED_ZH.md` (latest actual submission;
  job29627553 PENDING Priority,oneA100<=120min;2orders x3arms+base,128train/16exposeddev,<=112rollouts;
  279hash/256token-flow and prompt-ID pairs/17remote tests,CPU exit0;metric guard native-vs-legacy error retained;
  16 true-self+16 timeout controls,2 label-transport differences disclosed;0API,no scores;follow same job,section8)
- `paper/research/CODEX_PROGRESS_2026-11-23_INTERLEAVING_CONTROL_ZH.md` (latest zero-call order control;
  same128train,121 reordered/7passthrough; two orders have identical token lengths128/128;
  first-edge median64.4%->18.2%,open-edge availability38.6%->81.7%;256graph/token replays,132hashes,8tests;
  no model efficacy/training/GPU/API; next2x3 factorial protocol not submitted,no SOTA;section6)
- `paper/research/CODEX_PROGRESS_2026-11-23_NATIVE_SNAPSHOT_RESULTS_ZH.md` (latest terminal negative;
  job29625942 COMPLETED926s,3x64matched updates,16rollouts; official Edge base.2857/plain.3247/identity.0989/relation.0975;
  promotion failed;5timeouts on2sources all before first edge,train first-edge fraction median61.7%;
  45hashes/16metric replays/8tests,15renders+5failure slots,6PNG agent review;0newGPU/API,no SOTA;section8)
- `paper/research/CODEX_PROGRESS_2026-11-23_NATIVE_SNAPSHOT_QUEUED_ZH.md` (latest actual submission;
  job29625942 RUNNING1:57 on gcn57,no runtime/output yet;oneA100<=60min,3x64updates/128train,4dev x4arms<=16rollouts;
  12neural tests/128token-stream matches/12prompt-ID controls; CPU exit124 preserved,independent128 replay exit0;
  official metric+failure controls and base-aware promotion gate frozen,0API,no new scores; follow same job,section6-7)
- `paper/research/CODEX_PROGRESS_2026-11-23_NATIVE_SNAPSHOT_BLOCK_ZH.md` (latest native neural contract;
  128/128 source-isolated training memories,35756tokens,94.37% node/41.90% edge availability;
  internal native-DOT residual and same-capacity identity control,real tiny Qwen forward/cache/gradient passed;
  256/256 event-arm replays,50tests,0GPU/API/pretrained/training; next three-arm runner,section6-7)
- `paper/research/CODEX_PROGRESS_2026-11-23_NATIVE_TOKEN_MEMORY_ZH.md` (latest actual-token contract;
  12cached Qwen traces/8704tokens,11complete+1timeout retained,532memory changes/40causal cuts;
  2 naive decode revisions fixed via official DecodeStream; label-default view matches11 original renders;
  35tests,remote import+SSH failures preserved,local CPU recovery,0GPU/API/model; training integration next,section8)
- `paper/research/CODEX_PROGRESS_2026-11-23_NATIVE_DOT_OBSERVER_ZH.md` (latest zero-call interface;
  cached DOT22/24 preserved,2 prior failures; v2 early node/edge visibility native9->11/11,official2->11/11;
  1866prefix observations/66cutpoints,22tests,29+28hash checks; no model hooks/training/SOTA;
  next actual-token alignment and persistent identities,0API/GPU,no in-flight work,section8)
- `paper/research/CODEX_PROGRESS_2026-11-23_NATIVE_GAP_PARTITION_ZH.md` (latest zero-call diagnosis;
  24cached official/native outputs,common-valid10: native42/149 edges vs official119/149;
  native missing107=70 endpoints-present+37 endpoint-missing;26hash/4tests,0API/GPU;
  prior-preserving endpoint residual already exists,do not reinvent; native-DOT causal interface next,section8)
- `paper/research/CODEX_PROGRESS_2026-11-23_CALIBRATED_HEADS_RESULTS_ZH.md` (latest terminal;
  job29622261 COMPLETED693s,2x872updates/8nonempty rollouts; sequence Edge.0551,state.0823;
  6/8 path collapse,default labels/self-loops; training last-two shortcut228/364,off-shortcut70/136 vs54/136;
  26hash/8metric+trace replay,1732real CPU forwards,12tests,0API; stop replacement-head expansion,section8)
- `paper/research/CODEX_PROGRESS_2026-11-23_CALIBRATED_HEADS_RUNNING_ZH.md` (latest bounded control;
  job29622261 RUNNING,128train sources/866states,2arms x8epochs/872updates,8rollouts maximum;
  source replay866/hash129,5tests,0API; no new efficacy/SOTA; observe same job,section7)
- `paper/research/CODEX_PROGRESS_2026-11-23_HEAD_CALIBRATION_RESULTS_ZH.md` (latest terminal diagnostic;
  job29621688 COMPLETED192s,83train-state cache/6x60tiny-fit; old state heads stop83/83;
  single12/12 action, set edge binding1/4 vs typed4/4 but both0/4 edge actions; no rollout/SOTA;
  404actual CPU forwards replayed,9tests,0API; calibrate full single-target baseline first,section7)
- `paper/research/CODEX_PROGRESS_2026-11-23_HEAD_FACTORIAL_RESULTS_ZH.md` (latest terminal negative;
  job29620596 COMPLETED435s,4x326updates/16rollouts,12empty/all0edges; sequence_set Node.3846 only;
  47hash/16metric+trace replays,17tests; typed binding auxiliary CPU tested,866 coldstart rows prepared;
  no newGPU/API or SOTA, next optimization/feature-cache diagnosis before more rollouts; section8)
- `paper/research/CODEX_PROGRESS_2026-11-23_HEAD_FACTORIAL_RUNNING_ZH.md` (latest training pilot;
  job29620596 RUNNING at244s, features320/651; frozen4arms x2epochs,4exposed sources/16rollouts;
  14tests/32hash checks, CPU240s failure preserved then recovery passed; no efficacy/SOTA yet;
  observe SAME job, do not resubmit or edit frozen workers; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-23_ORDER_FRONTIER_ZH.md` (latest implementation/audit;
  v3 original IDs/prefixes144/144,432 order augmentations,596hash/576trace/17304actions replay;
  structural-set NLL+order control,34tests,0GPU/API/model training; v1scope-list failures/v2ID drift preserved;
  2x2 state-query x supervision runner still pending,no efficacy/SOTA,section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-23_TRANSFORMER_DIRECTION_ZH.md` (latest audit/design;
  internal residual transfer failed; shared-payload v2 evaluation exists: dev commit7->8/8,
  teacher edge payload exact0->4/8 NOT relation learning; order witnesses diagnostic-only;
  graph-state head candidate unproven,0newGPU/API,section5 handoff; older v2-unsubmitted status stale)
- `paper/research/CODEX_PROGRESS_2026-11-22_SHARED_PAYLOAD_RESULTS_ZH.md` (latest TERMINAL;
  job29597004 FAILED34s:cache initialization after torch,0weights/training/generation/API;collected,no retry;
  preparation144/144+4182token checks/466hash/22concrete tests valid; v2 bootstrap fixed locally,NOT submitted;
  no model gains/SOTA; freeze separate recovery only after new preflight/budget,section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_SHARED_PAYLOAD_QUEUED_ZH.md` (latest shared language preparation;
  v5 export144/144 references+4old states, original v4 still2/4; train3650/dev532 teacher payloads,
  4182tokenizer checks/466hash replay/19concrete tests; scope11 only4train papers,dev0;
  job29597004 PENDING Priority:1A10020min/64updates/24calls,0API,no SOTA; observe SAME job,section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_CONSTRAINED_PAYLOAD_RESULTS_ZH.md` (latest real8B constrained preflight;
  XGrammar6schemas/42CPU controls,22mask replays; job29596656 COMPLETED101s,4calls469tokens;
  schema4/4,commit4/4,native2/4; content copies state/None/root scope,11tests+4token replays;
  shared payload adaptation and2export defects before head comparison;0API/training,no SOTA; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_NATIVE_SCHEMA_REPAIR_ZH.md` (latest shared export/schema repair;
  v4 original-scope export128/128,3650payloads on128/128; prior121/128 Unicode and canon-scope flaw retained;
  11export contracts+6schema tests,1986hash checks,0API/GPU/generation; no token-mask integration or SOTA;
  use v4 parser, preserve old results; section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-22_STATE_BRIDGE_RESULTS_ZH.md` (latest real8B bridge preflight;
  v1CPU tokenizer failure retained,v2 job29595948 COMPLETED70s;42encodes/6payloads/2headsteps per arm;
  teacher1/4 committed but0/4 native-valid,debug0/2;36local/40CPU,42+6token replays;
  schema/HTML and13-edge scope-default export blockers,0API,no LMtraining/SOTA; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_COMMITTED_STATE_HEAD_ZH.md` (prior untrained state-head prototype;
  lossless128/128 twice,10typed actions+payload/pointer contract,27local+17CPU tests,27hash checks;
  state/sequence heads1,499,914params each;0GPU/API/LMtraining/generation,edit supervision absent;
  encoder/payloadLM/rollout integration pending,no new efficacy/SOTA,no live jobs; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_COMMON_NATIVE_SFT_RESULTS_ZH.md` (prior native-SFT common12;
  job29595389 COMPLETED324s,12new+60cached; SFT Edge.202119 vs base.333802,9loss/1win/2ties;
  28hash/12replays/12freeze checks,38tests; fixed-node coupled oracle.527240,SFT.570448;
  10PNG/3reviewed,6armTeX+v2plot,0training/API; no SOTA, state-head still untrained; section8)
- `paper/research/CODEX_PROGRESS_2026-11-22_COMMON_OFFICIAL_RESULTS_ZH.md` (prior terminal common-input E2E;
  job29594818 COMPLETED1095s,48new+12cached; Edge coupled.214659/native.333802/official.796296;
  failed gate,original audit flag failure retained; scoped v2 99hash/48replay,27tests/184artifact hashes;
  54PNG/5reviewed,TeX uncompiled; failure-only repair ceiling.381325,0training/API; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_COMMON_OFFICIAL_RUNNING_ZH.md` (prior common-input E2E;
  job29594818 RUNNING98s, firstnative outputEOS470tokens;4arms x12,max48generations/1A10070min,
  15local+21CPU tests,0training/API; exactofficial descriptions/gold decoder parity12/12;
  preflight read-only transfer recovery, no new efficacy/SOTA; observe same job,section8)
- `paper/research/CODEX_PROGRESS_2026-11-22_SEPARATOR_RESULTS_ZH.md` (latest isolated-format intervention;
  job29594578 COMPLETED225s,32continuations/64forwards,131hashes,31tests,0training/API;
  same-content one-token change: base edge-first2->7/8,SFT3->8/8; not semantic/E2E gain;
  common official12 inputs and .796296 Edge replay ready,0new benchmark outputs; section8)
- `paper/research/CODEX_PROGRESS_2026-11-22_NATIVE_PHASE_RESULTS_ZH.md` (prior training-prefix diagnosis;
  job29594401 COMPLETED233s,32continuations/64candidate forwards,131hashes,19tests,0training/API;
  base/SFT both7/8 create-before,6/8 edge-after; first-action and separator confounds exposed,
  32raw outputs reviewed,not new-source/SOTA; paired delimiter control next,section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_NATIVE_CONTROL_RESULTS_ZH.md` (prior terminal controls;
  job29593796 COMPLETED966s,32new/48cached slots, native base/SFT Edge.237261/.248416 vs weighted.310790/coupled.256412;
  67hash/32replays,59PNG/12viewed,27tests,7nativeSFT node-list timeouts,128target parity;
  no stable module gain/SOTA,0newGPU/API,no live jobs; phase-transition diagnosis next,section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_TRANSFORMER_DECISION_ZH.md` (latest architecture decision;
  internal residual already implemented but transfer gate failed; CoSec external co-decoding distinction;
  native control job29593796 observed RUNNING254s, frozen verify passed,0newGPU/API; section4 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-22_EVIDENCE_TRANSFER_RESULTS_ZH.md` (latest transfer terminal;
  job29593013 COMPLETED1246s,48attempts37valid, coupled Edge.256412 < weighted.310790;
  frozen gate FAIL,98hash/48replays,37renders/10viewed,TeX+plot,13tests;
  new native DOT control job29593796 submitted:1A10045min/max32generations/0training/API;
  posthoc same sources,different native training seed/format; observe SAME new job; sections7-8)
- `paper/research/CODEX_PROGRESS_2026-11-22_EVIDENCE_TRANSFER_RUNNING_ZH.md` (latest new-source inference;
  job29593013 RUNNING,16 new papers x3 frozen arms,max48 generations/1A10060min,0training/API;
  snapshot14 responses:10 complete/3timeouts/1format, no final scores;21CPU+10local tests,
  747metadata/7parser custody,16-reference review/11local checks; observe SAME job; sections7-8)
- `paper/research/CODEX_PROGRESS_2026-11-22_EVIDENCE_RESULTS_ZH.md` (latest terminal3arms;
  job29592220 COMPLETED1187s,48attempts42valid, coupled16/16 Edge.324665 vs independent14/16 .275670
  and weighted12/16 .278855; development gate passes, concentrated/reliability gains,not SOTA;
  116hash/48replays,42renders/7viewed,TeX+plot,0newGPU/API; new-source confirmation next; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_EVIDENCE_COMPARABILITY_ZH.md` (latest source/protocol audit;
  same job29592220 RUNNING,3x64updates logged,generation in progress; native comparison shares128/16
  sources/Qwen3-8B but differs serialization/seed/tokens/caps; official manual12 different backbone/sources;
  4tests/13hashes,0newGPU/API, no efficacy/SOTA yet; section6)
- `paper/research/CODEX_PROGRESS_2026-11-22_EVIDENCE_PRECISION_ZH.md` (latest three-arm launch;
  v1 job29591995 FAILED91s before training,plain BF16 mean.0543>.02; precision29592080 COMPLETED73s,
  6conditions/306forwards,FP32means~1.4e-5,topk ties disclosed; v2 job29592220 last PENDING;
  new1A10090min,3x64updates/max48generations,0API; same semantic gate,no efficacy yet; section6)
- `paper/research/CODEX_PROGRESS_2026-11-22_SOURCE_EVIDENCE_CONTRACT_ZH.md` (latest internal prototype;
  coupled vs independent source/object reads,2,312,704params each;34CPU tests,35hash checks;
  v1 train127/128 NFC failure retained,v2 train128/128+dev16/16 unchanged;0GPU/API/training;
  no efficacy/SOTA, next bounded same-supervision three-arm training plus8B BF16 preflight; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_LABEL_OBJECTIVE_RESULTS_ZH.md` (latest four-cell terminal;
  job29590960 COMPLETED1312s,4x64updates,64generations59valid/5failures; both Edge.3535 vs endpoint.3052,
  Node/validity lower,gate failed,CI crosses0; two concentrated gains,dev01 relation errors persist;
  148hash/64metric replays,20tests,59renders/6viewed,paired plot+TeX;0API,no live job; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_LABEL_OBJECTIVE_RUNNING_ZH.md` (latest four-cell objective control;
  job29590960 RUNNING,last plain56/64updates;128 unchanged training,16 exposed dev,max64generations;
  128/1783-label CPU audit,12tests,128token roundtrips/512objective checks; new1A10090min,0API;
  no new quality result or architecture claim; primary both-endpoint frozen; observe SAME job; section6)
- `paper/research/CODEX_PROGRESS_2026-11-22_CALIBRATION_RESULTS_ZH.md` (latest natural calibration negative;
  job29590476 COMPLETED339s;16teacher+2parity+16generations,all16 valid; b=.34707;
  both8 Node.5636/Edge.4213/fullEdge.3837;6 identical pairs,2 relation changes invisible to metrics;
  72hash/364teacher/16metric checks,10unique images;4case source-detail omissions,not human gold;
  stop threshold sweeps; content/granularity hypothesis untrained;0API/new training,no live job; section8)
- `paper/research/CODEX_PROGRESS_2026-11-22_CALIBRATION_QUEUED_ZH.md` (latest same-checkpoint scalar control;
  job29590476 PENDING/Priority; new1A100/30min,16teacher forwards+2short parity+16generations;
  16calibration/8new development,364positions;28distinct tests,0API/training; no measured outcome yet;
  do NOT resubmit; observe same job,terminal collect/evaluate/verify/visual review; section6)
- `paper/research/CODEX_PROGRESS_2026-11-22_CALIBRATION_CONTRACT_ZH.md` (latest natural calibration control;
  fresh16 calibration+8 development sources; 380/380 real Qwen token positions,364 calibratable,0 exclusions;
  19 tests/651 hash checks; CPU only,0model/GPU/API/generation,intercept NOT fitted;
  classic scalar baseline implemented,not architecture novelty; next bounded logits then frozen paired generation; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_BALANCED_IDENTITY_ZH.md` (latest balanced NEW/reuse controls;
  job29590297 COMPLETED120s/24scores,weighted6/8,joint off/on5/8; no false-reuse,source reuse errors;
  all8 R margins rise but all4 paired separations shrink; scalar oracle intervals exist,not deployed;
  32distinct tests/50hash/8text+4prefix checks;0generation/training/API,no live job;
  stop unchanged memory scaling; next disjoint-source calibration strong control; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_INSTANCE_MARGIN_ZH.md` (latest same-checkpoint toggle;
  job29590133 COMPLETED104s,24fixed-prefix scores/0generation/training/API; error P(reuse).3206->.4376,
  still wrong and weighted.4375; forced correct-index.9039->.8756, no top1 flips; all4 probes require reuse;
  train128 source new373/reuse1425,not semantic gold;21tests/51hash/8token+cached parity;no live job;
  next genuine-new/identity controls,not global reuse bias or memory scaleup; section7)
- `paper/research/CODEX_PROGRESS_2026-11-22_RELATION_COUNTERFACTUAL_ZH.md` (latest controlled4-pair diagnostic;
  job29589820 FAILED79s/1prefill; resume29590020 COMPLETED178s/15outputs, original failure retained;
  common7 completions byte-identical, both6/7 exact,2/3 unaffected pairs; duplicate Proposal in both;
  joint142/142 queries exercised, no mechanism gain/SOTA;37tests/35collection+48eval hashes/15renders reviewed;
  257total GPU seconds,0API/training,no live job; next identity/probability diagnostic,not memory scaleup; section8)
- `paper/research/CODEX_PROGRESS_2026-11-22_PARTIAL_SUPERVISION_ZH.md` (latest partial-label interface;
  train8:5 clauses/3 consistent/2 conflicts, agent weak labels only; cached4sources x6arms:46pass/8conflict/6unknown;
  dense counterexample54pass/6unknown with1236 added edges, not a repair;41tests/39input+3output hashes;
  condition_source is generated source-node not prompt-evidence ablation;0API/GPU/training; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-22_SOURCE_CONTRACT_ZH.md` (latest source-only train8 audit;
  2 description/reference path disagreements,2 compatible cases,4 ambiguous; not prevalence/gold;
  8 exact spans/6 path checks,4 tests/9 artifact hashes; internal evidence-conditioned design proposed only;
  failed six-arm memory trial unchanged,0API/GPU/new predictions; sections4-6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-22_ACTION_TRIAL_RESULTS_ZH.md` (latest six-arm terminal;
  job29588536 COMPLETED2288s,6x64updates,96attempts:92valid/4timeouts; joint Edge.2972<weighted.3139;
  frozen gate failed, stop unchanged memory scaleup; matched-node blocked edges176 both;
  dev07 higher F1 but0/2pooling-DNN paths, dev11 naming drift; 410hash/96replays/210browser checks;
  4new source-role tests,4source self-reviews,3plots/TeX snippets;0API,no live job; section8)
- `paper/research/CODEX_PROGRESS_2026-11-22_ACTION_TRIAL_RUNNING_ZH.md` (prior same-job status;
  job29588536 RUNNING,all6x64updates complete,33sequence-complete/2timeouts/36attempts at11:29UTC;
  realBF16 integration passed, no final quality scores; report exporter6new+5existing tests passed;
  plot/TeX/gallery preparation only, not rendered/reviewed; 0new jobs/API, frozen sources unchanged;
  observe SAME job, terminal collect/evaluate/export/review; section6)
- `paper/research/CODEX_PROGRESS_2026-11-22_ACTION_TRIAL_QUEUED_ZH.md` (prior real8B six-arm trial;
  job29588536 PENDING/Priority, no new training scores; matched-global same parameters/loss implemented;
  32CPU+5local distinct tests,27source/24bundle hashes,128train/16exposed dev,reference-free dev bundle;
  new1GPU150min/max96generations,0API/download/retry; analysis plan frozen before submission;
  observe SAME job, no source edits/resubmission; terminal collect/evaluate next; section6)
- `paper/research/CODEX_PROGRESS_2026-11-22_ACTION_LOCAL_TRANSFORMER_ZH.md` (latest internal action-local prototype;
  prior LM head preserved, no auxiliary loss, prefix-only NEW/reference role-conditioned residual;
  28CPU tests/42hash checks,128training prepared,3596/3596 operation queries,11675 contexts;
  0pretrained8B/training/GPU/API/benchmark predictions; not efficacy/SOTA;
  next matched-global ablation and shared runner before new bounded GPU trial; sections5-7)
- `paper/research/CODEX_PROGRESS_2026-11-22_GAIN_ATTRIBUTION_ZH.md` (latest zero-call attribution;
  30.52% of weighted Edge gain is unchanged-topology dev11 naming; shared alias gap .05658->.03931;
  seven positive-source partial path checks are post-hoc, not semantic gold; memory gate still failed;
  405+129hash checks,90 metric replays,6 failures retained,8tests; verifier transport fix documented;
  no new GPU/API/generations; next direct action mechanism needs frozen controls/budget; sections5-8)
- `paper/research/CODEX_PROGRESS_2026-11-22_INSTANCE_SUPERVISION_RESULTS_ZH.md` (latest six-arm terminal;
  job29586726 COMPLETED1997s,6x64updates,96attempts:90complete/4format/2timeout;
  Edge plain .3067,weighted .3633,static .2362,self .2731,jointCE .2996,jointAux .2758;
  frozen gate failed,stop unchanged memory scaling; dev15 high F1 but0/3fusion paths;
  405+152hash checks,212browser checks,3source visual self-reviews,0API,no live worker; sections7-8)
- `paper/research/CODEX_PROGRESS_2026-11-22_DIRECT_INSTANCE_SUPERVISION_ZH.md` (latest six-arm internal supervision trial;
  compiled roots shared,3596 causal NEW/reuse decisions,128train/16exposed dev,30CPU+12local tests,68hash checks;
  job29586726 RUNNING,real8B BF16 gradients passed,plain40/64updates at latest snapshot; no scores yet;
  1GPU150min/max96generations/0API,stop unless joint_aux beats plain/weighted/static controls;
  observe SAME job,do not resubmit/edit frozen code; sections5-8)
- `paper/research/CODEX_PROGRESS_2026-11-21_CREATION_INSTANCE_RESULTS_ZH.md` (latest real8B three-arm terminal;
  job29564859 COMPLETED1436s,all3x64updates/48generations; strict valid8/8/8,Edge .1430/.1661/.1398;
  root-only diagnostic14/13/15,Edge .2822/.2261/.2471,24old scores unchanged,no gain/SOTA;
  6timeouts:3root bookkeeping/3graph-label degeneration; dev15 joint named streams but0/3required fusion paths;
  31local+25CPU tests,398hash/196browser checks,0API,no live job; stop unchanged scaleup; sections7-8)
- `paper/research/CODEX_PROGRESS_2026-11-21_CAUSAL_INSTANCE_BLOCK_ZH.md` (latest internal Qwen instance residual;
  causal CREATE/edge memory, original LM head, shared CE and cached generation implemented;
  25 tiny-Qwen CPU tests,128 tokenized training inputs,16 public dev prompts,22 hash checks;
  0 pretrained8B/training/GPU/API/new predictions, no effect/SOTA; next real matched three-arm trial;
  sections6-7 next steps and handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_CREATION_SUPERVISION_ZH.md` (latest train-only interleaved CREATE/REUSE;
  128/128 targets,256 native roundtrips,39 repeated-label sources,138 same-label CREATE/196 ambiguous REUSE;
  6-source agent text/target review:2 local facts,0 full-graph gold, reference/granularity issues retained;
  31tests/12hash checks,0GPU/API/model predictions; no trained block or gain. Next token/causal-memory integration;
  sections4-6 contract, next steps and handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_INVENTORY_RESULTS_ZH.md` (latest terminal inventory test;
  job29562631 COMPLETED1023s,47calls/0training/API; direct16/16 vs inventory13/16,
  Node .6025->.4731,Edge .3339->.2469,1.70x generation time, no gain/SOTA;
  175artifact hashes/90browser checks/8case visual reviews/11tests; serialization failure preserved,
  32replayed records identical. Stop this prompt scaleup; instance CREATE/REUSE block idea unimplemented;
  no pending job, sections5-7 next steps and handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_INVENTORY_EXECUTION_ZH.md` (latest inventory intervention in flight;
  v1 job29562181 terminal86s,32FileNotFound attempts/0outputs quarantined; probe29562358 terminal62s,
  all4 probes identify inaccessible default Triton cache. v2 job29562631 RUNNING elapsed190s at19:16UTC;
  job-local cache+real8B smoke passed,5stage outputs/6attempts, no final scores;8local+8CPU tests;
  same16exposed,1GPU55min/max48benchmark+1smoke,0training/API. Observe SAME job, do not resubmit; section6)
- `paper/research/CODEX_PROGRESS_2026-11-21_RESIDUAL_INVENTORY_ZH.md` (latest zero-call mechanism/ceiling audit;
  prior-preserving endpoint hidden adapter,27tiny-Qwen CPU+9local tests,215artifact hashes;
  fixed-node sequence oracle Edge .4863 vs actual .2798,97/160 edges blocked in13valid;
  missing nodes73 incl33 repeated-label/32 literal-mention,overlapping categories;
  0GPU/API/benchmark generation; stop endpoint-only scaleup, node-inventory intervention next; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_SAME_WEIGHT_DECODER_ZH.md` (latest same-joint-LoRA decoder diagnostic;
  job29561202 COMPLETED402s,16new+16cached,0training/API; common compiler13/16 both,
  Node .4868 equal, Edge pointer .2436 vs LM .2798,4wins/0losses/12ties, exposed-dev not SOTA;
  116hash/84browser checks,16local+11CPU tests; no pending job; residual-prior candidate next; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_MIXED_INSTANCE_RESULTS_ZH.md` (latest real8B three-arm trial;
  job29559777 completed1293s,48generations,all3x64updates; strict native3/5/5 of16;
  separate zero-call root/key replay15/13/13, Edge LM .2872/self .2257/joint .2436, no gain/SOTA;
  29local+20CPU tests,170original/133replay hash checks,58/114browser checks; no live jobs;
  next same-joint-LoRA LM-reference decoder16-case diagnostic, not unchanged scale-up; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_MIXED_DECODER_ZH.md` (latest full-chat/mixed decoder integration;
  tiny realQwen+PEFT causal/cache/gradient tests,33local+19CPU; fixed multitoken LM-reference trie;
  train128/dev16 prepared,3596pointer targets/4695masked tokens,13collection+7source hashes;
  no pretrained8B/GPU/API/benchmark generation; next freeze real three-arm runner, not SOTA; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_INSTANCE_POINTER_ZH.md` (latest direct endpoint supervision prototype;
  native128/128,256 reorder roundtrips; Qwen token boundaries128/128 and3596refs after Unicode fix;
  dynamic instance head plus same-capacity self control,25local+9CPU tests,10hash checks;
  no new benchmark training/GPU/API/generation, no gain/SOTA; next full mixed-decoder integration; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_STRUCTURE_ADAPTER_RESULTS_ZH.md` (latest terminal real8B architecture pilot;
  job29557659 COMPLETED854s,128train/16exposeddev,32/32parsed; self Edge.350193,joint.348828;
  joint-self CI crosses0, no mechanism gain/SOTA;219hash/150browser checks,3 predeclared visual reviews,0API;
  stop unchanged latent-CE scaling; next instance/endpoint supervision contract, no pending job; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_STRUCTURE_ADAPTER_QUEUED_ZH.md` (historical live paired memory pilot;
  job29557659 RUNNING,elapsed6m35s; real8B zero-gate/causal gates passed,cache not exact but relative gate passed;
  self/joint both2epochs64updates complete,2.165M params,same token totals,10/32 generations returned;
  oneGPU45min,0API,no scores yet; observe SAME job, no retries/frozen edits; section0 then6)
- `paper/research/CODEX_PROGRESS_2026-11-21_STRUCTURE_MEMORY_ZH.md` (latest training contracts/adapter;
  77 CPU tests,22 source checks; label-only matching ambiguous,64 tiny cases1 suboptimal/2 order-sensitive;
  128train label audit841 literal/851 nonliteral/21 unknown; joint/self gated memory2.165M params;
  no real Qwen hook/training yet,0GPU/API/generation; next real-model identity/causality then paired pilot; section5-6)
- `paper/research/CODEX_PROGRESS_2026-11-21_INCIDENCE_PROTOTYPE_ZH.md` (latest neural prototype;
  node/edge incidence feedback implemented,52 CPU tests,128/128 train target projection;
  10 graphs/27 extra parallel edges,1.08M random-feature probe,13 source checks;
  no labels/matching/scope prediction yet,0training/API/GPU/generation,no SOTA; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_SCOPE_RESULTS_ZH.md` (latest terminal scope control;
  job29555725 COMPLETED492s/32calls; SFT parses16/16 but Edge.2556 vs unpenalized.3056;
  close penalty search, no SOTA; 34tests,391hash checks,75images/150browser checks,0training/API;
  native training128/128 roundtrip, fullJSON median2.41x DOT bytes; compact-target work next; section7)
- `paper/research/CODEX_PROGRESS_2026-11-21_SCOPE_CONTROL_QUEUED_ZH.md` (latest submitted scope control;
  job29555725 PENDING/Priority at15:37UTC, same16/base+existingSFT, completion-only penalty1.1;
  max32calls/oneGPU30min,0training/API/download/retry,30tests and16CPUchecks; no new scores;
  frozen six-cell analysis, observe SAME job then collect/evaluate; section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_REPETITION_RESULTS_ZH.md` (latest terminal control;
  job29555001 COMPLETED561s/32calls, same16 four-cell comparison; SFT parsed11->15 but Edge.3056->.2469;
  stop global-penalty promotion and unchanged SFT scaling; 28tests,258hash checks,73images/146browser checks;
  0newtraining/API, CPU confirms prompt-copy penalty confound not causal proof; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_REPETITION_CONTROL_QUEUED_ZH.md` (latest submitted control;
  same16exposed sources/base+existingSFT,penalty1.1 fixed,job29555001 PENDING Priority at15:14UTC;
  max32calls/singleGPU30min,0newtraining/API;15tests/16CPUchecks,frozen4cell analysis,no new scores;
  observe SAME job then collect/evaluate,do not resubmit;section4 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_DIRECT_GENERATION_CONTROL_ZH.md` (latest same8B direct SFT;
  128train/16source-isolateddev,2epochs64updates,job29554136 COMPLETED832s/32calls;
  Edge.3339->.3056,parsed16->11;5repetitive timeouts retained,not SOTA/novel gain;
  versioned evaluator tuple fix,73files/60tests/43SVG86browser checks,0API;section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_CLAUSE_METRIC_GATE_ZH.md` (latest method-elimination probe;
  6 exposed train-role sources/12 drafts,ordinary local teachers12/12 but official Edge.6713->.6618;
  job29553572 COMPLETED109s,24same8B calls,full repair1/5 vs focus3/5 with1format failure;
  no official net gain,3 posthoc collateral regressions;45tests,51files,0training/API;section9)
- `paper/research/CODEX_PROGRESS_2026-11-21_REAL_ERROR_SUPERVISION_ZH.md` (latest real-draft collection;
  non-test train-role16 sources/32calls,job29552883 COMPLETED599s;official Edge.7932 vs Qwen.2105,
  not heldout or method/SOTA;4 parse failures retained,reference/text conflicts and one ordinary-edge teacher;
  35tests,45collected files,43SVG/86browser checks,0training/API;no full-graph gold;section8)
- `paper/research/CODEX_PROGRESS_2026-11-21_ACTION_DIAGNOSIS_ZH.md` (latest completed diagnosis;
  firstjob29552039 cache FAILED77s retained; continuation29552305 COMPLETED124s,35scores+16generations;
  train6/6no-op,oracle-type repair0/8,merge source2/4 and incidence0/4;49tests,57files,0training/API;
  stop original SFT/header-only expansion; real-error supervision and constrained object predictions next;section6)
- `paper/research/CODEX_PROGRESS_2026-11-21_SFT_RESULTS_ZH.md` (latest actual training results;
  job29551034 COMPLETED1228s,both3epochs/48calls;action16/16no-op,corruption repair0/8 vs rewrite1/8;
  exact4/12 vs2/12 is preservation not gain,natural Edge unchanged;67files/164artifacts/68tests,
  54SVG/108browser checks,TeX+gallery;0API/retry,no SOTA;section6 diagnose before further training)
- `paper/research/CODEX_PROGRESS_2026-11-21_SFT_PILOT_ZH.md` (in-flight real LoRA pilot job29551034;
  RUNNING snapshot13:02UTC,base14complete/2truncated,rewrite60microsteps;102pairs/42figures/41papers,
  same-input rewrite/action targets,16eval inputs/48calls,singleGPU90min cap,0API/download/retry;
  66tests,220token checks; no trained effect yet; observe same job then collect/evaluate,section6)
- `paper/research/CODEX_PROGRESS_2026-11-21_SHARED_ACTION_TARGETS_ZH.md` (latest shared relation editor/transport;
  204existing synthetic targets execute and recover,complete rewrite/delta also204/204;83exposed sources,
  59tests,410input+8source+411artifact hashes,0API/GPU/training; not learned gain;section6 training handoff)
- `paper/research/CODEX_PROGRESS_2026-11-21_JOINT_EDIT12_ZH.md` (latest actual paired editor GPU pilot;
  job29550137 COMPLETED285s/24calls; bare-array compatibility replay ordinary11/12 vs joint9/12,
  Edge.3254/.3386 but Node.4734/.4089,no significant gain,new joint operation used0times;
  case18 label-only matches full scores despite8extra parallel edges;50tests,0API/training;section6)
- `paper/research/CODEX_PROGRESS_2026-11-21_JOINT_ACTION_ZH.md` (latest executable joint instance action;
  38synthetic split restores+83noops all121 recover,ties ordinary delta;38SVG,67tests,0API/GPU/training;
  posthoc schema projection8B50->56/68 still below context65,original scores unchanged;
  action contract is not learned gain/SOTA;next matched model repair experiment;section6)
- `paper/research/CODEX_PROGRESS_2026-11-21_GROUNDING24_ZH.md` (latest actual approved GPU pilot;
  job29549557 COMPLETED371s,24calls/23EOS/16contract-valid; 8B50/68 assisted-known vs context65/68;
  14/32partial path passes,23independent checks,44tests,0API/download/retry/training; not SOTA;
  authorization blocker resolved,budget consumed; do not scale this prompt;section6)
- `paper/research/CODEX_PROGRESS_2026-11-20_AUTHORIZATION_BLOCK_ZH.md` (historical blocker, resolved2026-11-21;
  binding24 package reverified/12sources,no local outputs or approval; original draft24 approval consumed;
  same dependency persisted across multiple rounds,local preparation finished; goal blocked,not complete;
  resume only on new explicit singleGPU15min/24binding-call approval;section3)
- `paper/research/CODEX_PROGRESS_2026-11-20_E2E_EVIDENCE_ZH.md` (latest publication evidence audit;
  four recent real-model runs/three protocol blocks,40papers/120slots/9rows,11failed slots retained;
  no positive Edge gain or ranked SOTA rows;732input hashes/50tests,2page ICLR-style TeX/PDF;
  no new inference/API/GPU,old approval consumed,new binding approval pending;section5)
- `paper/research/CODEX_PROGRESS_2026-11-20_GROUNDED_PATH_ZH.md` (latest binding/path audit;
  same24drafts/12exposed sources,96program arms/128clauses: context26path passes but20assisted-binding
  partial passes,2misbound from1source/4unresolved; no graph changes or SOTA;92independent checks,
  90tests,0model/GPU/API,old draft approval consumed,new binding approval pending;section6)
- `paper/research/CODEX_PROGRESS_2026-11-20_CONTEXT_GROUNDING_ZH.md` (latest real-draft binding control;
  same24drafts/12exposed sources,600grid records: context lexical65correct/2wrong/1abstain on68known,
  only2source gains,unresolved assertions5->6,scope-language probes2/4; no E2E/SOTA/training claim;
  74tests/600invariance checks,2page ICLR-style TeX/PDF,0model/GPU/API;section6)
- `paper/research/CODEX_PROGRESS_2026-11-20_BOUNDARY_LP_ZH.md` (latest classic fixed-side LP control;
  24exposed synthetic conditions/7arms/11newELK,uniform labels: split17->cornerLP22 of24;
  two capacity failures retained; real24draft/96input replays all unchanged,no new real gain/SOTA;
  2736port observations,101tests/672gallery checks,0model/GPU/API;section7)
- `paper/research/CODEX_PROGRESS_2026-11-20_PORT_CAPACITY_ZH.md` (latest synthetic capacity stress;
  24conditions/0real sources,54ELK/72slots,uniform labels: joint native12/west14/split17 of24;
  corner regressions8.485 and side-capacity failures retained,not SOTA/generalization;
  912endpoint checks,94tests/288gallery checks,0model/GPU/API;next constrained port allocation;section6)
- `paper/research/CODEX_PROGRESS_2026-11-20_INCIDENT_PORTS_ZH.md` (latest full-incidence2x2+native;
  24cached drafts/12sources,6actual layouts/120slots,uniform label repair240scores; fair joint15->16/24,
  all-west ties all-split after labels,only1source gain/classic not SOTA;96actual port checks,88tests,
  480gallery checks,0model/GPU/API;stronger baseline,remaining7font+1known metric failure;section6)
- `paper/research/CODEX_PROGRESS_2026-11-20_SELF_LOOP_FACTORIAL_ZH.md` (latest self-loop2x2;
  24cached drafts/12sources,4actual layouts/96slots,2affected; raw joint14->15 but label-aware merge stays14,
  combined15; ports introduces text collision/external incoming-head clash6units; classic not SOTA;
  marker-start blind spot separately audited,76tests/192gallery checks/274label observations,0GPU/API;section6)
- `paper/research/CODEX_PROGRESS_2026-11-20_TYPOGRAPHY_ORDER_ZH.md` (latest typography/order control;
  24 drafts/12 sources,48 new layouts: v2 ordering confound16node/15edge; v3 restores24/24 IDs/order,
  raw geometry19/24 incl1 browser-confirmed combining-mark false positive, partial joint10->14/24;
  classic formatting not SOTA;64 tests+35subtests,192 gallery checks,0model/GPU/API;section6)
- `paper/research/CODEX_PROGRESS_2026-11-19_MEASURED_LABELS_ZH.md` (latest classical label-only control;
  24 cached drafts/12 sources,8 labels moved in5 drafts/19 byte-identical; browser clipped4->0,
  geometry20->21/24, relation24/24 and partial joint10/24 unchanged; residual pair342 states no gain;
  48 tests+11subtests,69 label remeasurements,96 gallery checks,0model/GPU/API; no SOTA;section6)
- `paper/research/CODEX_PROGRESS_2026-11-19_CACHED_DRAFT_LAYOUT_ZH.md` (latest real cached-draft spatial controls;
  24 drafts/12 sources,48 layouts: independent geometry20/24 relation24/24 vs shared18/24 and23/24;
  partial joint10/24 vs8/24, native fonts14 vs10 confound cross-model reading;41 tests+11subtests,
  48 font checks,144 gallery checks,0newGPU/API/training; no SOTA; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_LEXICAL_GROUNDING_ZH.md` (latest strong zero-call binding controls;
  24 drafts/12 sources, TF-IDF60correct/2wrong/6abstain on68 assisted-known roles vs exact44/0/24;
  joint60/3/5, full10-condition grid retained, not SOTA;152 tests; frozen offline runner plus24 CPU
  tokenizer checks548-1276tokens,0model/GPU/API/training, new GPU approval pending;section6)
- `paper/research/CODEX_PROGRESS_2026-11-19_GROUNDING36_ORDER_ZH.md` (latest local 12-source audit;
  36 programs/48 clauses, assisted model unknown19->9/32, not generation gain; Text2Arch08 order repair6/6
  vs append3/6 with cycle, correct Qwen unchanged, officialEdge0 unchanged;126 tests,78 independent checks;
  24 topology-blind grounding requests prepared,0 executed, new GPU approval pending;0API/GPU/training;section6)
- `paper/research/CODEX_PROGRESS_2026-11-19_SCOPED_CONTROL_ZH.md` (latest local classical repair control;
  one post-hoc source/3 programs/12 conditions:9unknown,2outputs,1infeasible; Qwen22 append6/9 vs minimum-edit9/9;
  deletes3/adds3, bound6, other relations retained, officialEdge0 unchanged;96 tests,18 independent rule checks;
  v1 ordering-check failure retained, v2 complete,0API/GPU/training,no SOTA;section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_READER_SUPPORT_ZH.md` (latest local parser-support replay;
  all36 reference/model programs supported,36 independent atom checks,22 BFS checks,76 tests;
  Text2Arch partial16 now7true/1false/8unknown, Qwen5/0/11; official scores/raw outputs unchanged;
  read-only anonymous scopes and explicit comment transport, no model gain/API/GPU/training;section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_RESERVED_DRAFTS_ZH.md` (latest actual reserved development12/two models;
  job29475401 COMPLETED461s,24/24 EOS; Text2Arch Node/Edge .5237/.3369,Qwen8B .4818/.3676;
  partial16 unknown10/11, one post-hoc case22 has3 reversed Input edges; expert controls only, no training/SOTA;
  reference transport/coverage audit,36-image gallery72 checks,0API/download/retry;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_RELATION_REPLACEMENT_ZH.md` (latest literature/evidence decision;
  CoSec and structured repair neighbors; proposes relation-replacement outcome learning, not validated;
  reads post-hoc guard audit72/one newly annotated source: former edit3/4 becomes partial2/4;
  24 sources reserved12dev/12confirmation, not checkpoint-unseen; no new runs/API/GPU;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_LOCALIZED_EDIT_ZH.md` (latest actual localized-feedback all12/Qwen3-8B;
  24 generations complete, job29473477 COMPLETED208s; partial known errors rewrite1/4,edit3/4 vs parent0/4;
  reference Edge .8390/.7921 no gain, branch contradiction remains,edit protected1unknown; no training/SOTA;
  34 renders,68 browser checks,43 tests,0API;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_COSEC_COUNTERFACTUAL_DECISION_ZH.md` (latest literature/evidence decision only;
  CoSec and nine neighbor categories; proposes original-object counterfactual relation supervision, NOT validated;
  retains spatial ties, strong four errors uniquely bound and0/4 repair; no new inference/training;section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_GROUNDED_EDIT_ZH.md` (latest actual Qwen3-8B paired expert-assisted12;
  all24 generations complete;rewrite/edit parsed12/11,Edge .8693/.7963;known relation failures repaired0/4 both;
  11 empty edit packets,22/22 valid native endpoint/attribute sets unchanged;score gain parser/label only;
  34 native renders,68 browser checks,51 tests;job29472075 COMPLETED257s,0API/training;section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_IDENTITY_LOCKED_ZH.md` (latest zero-inference opportunity audit;
  all29 exposed sources/41 profile records: strong four local errors uniquely alias-bound, three ambiguous cases pass;
  identity-locked partial checker rejects16/16 disjoint-decoy attacks vs existential0/16 rejections;
  5 correct-extra and5 rename controls preserved,66 independent clause checks,48 tests,0API/GPU/training;
  joint correspondence need NOT established, no learned gain/SOTA;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_QWEN_FAILURE_AWARE_ZH.md` (latest measured paired Qwen3-8B16;
  repair29 complete/3 context skips; raw/executable Edge .2858/.2483,1 loss15 ties,no gain;
  five parsed reviews118 claims,zero unmet;39 native renders,59 tests,78 browser checks;
  lossless prompt v2 reduces tokens17%,CPU preflight3->0 failures,NOT rerun quality;
  total55 calls/35m10 GPU including failed prefix,0API/training;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_COSEC_GROUNDED_REPAIR_ZH.md` (latest research decision, not experiment;
  CoSec and nine neighbor categories; strong-baseline evidence favors testing grounded relational repair,
  joint correspondence/editing remains untrained; spatial and instance-splitting claims not established;
  no new runs/API/GPU; section6 handoff, measured results remain in STRONG_BASELINE_TEXT)
- `paper/research/CODEX_PROGRESS_2026-11-19_STRONG_BASELINE_TEXT_ZH.md` (latest strong-checkpoint text audit;
  all12 cached sources,9 partial probes/3 deferred;strong profile4 local pass,4 fail,1 parse failure;
  references also fail2;four expert edge-only interventions satisfy local goals,official score drops2;
  not learned gain/SOTA;61 tests,36 artifact hashes,8 native renders,0API/GPU/training;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_NATURAL_LOCAL_SUPERVISION_ZH.md` (latest supervision and hypothesis audit;
  all17 exposed selections,12 executable partial contracts/5 deferred,6 repair failures+6 preserve controls;
  45 quotes,94 mutations,24 renames,48 independent checks;append-only reward loophole12/12;
  guard returns unknown,not full semantic validation or learned gain;0API/GPU/training;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_TOPOLOGY_METRIC_ZH.md` (latest executed scorer qualification;
  supplemental label-optimal topology metric:204 controls+24 cached checkpoint,1824 order/mode records;
  1744 witnesses/218 independent matchings/436 isomorphisms;dev24 eight arms replayed,no gain;
  40 tests,v1 JSON failure retained,v2 complete,0API/GPU/training;section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_JOINT_BINDING_DECISION_ZH.md` (latest research decision, not experiment;
  CoSec plus editing/joint-IE/order-invariant graph generation neighbors; variable-instance joint repair hypothesis;
  distinguishes naming symmetry from real merges, specifies matched 2x2x2 training controls;
  no implemented learning gain/SOTA, no new experiment/API/GPU; section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_BINDING_SUPERVISION_METRIC_ZH.md` (latest executed supervision/metric audit;
  96 exposed sources,13 quarantined,83 sources/204 native denoising pairs rendered and inverse-replayed;
  official Edge F1 order-sensitive35/83 identical graphs; cached checkpoint12 .7963->.6243 on reversal;
  unchanged official scores retained,no learned gain/SOTA;36 tests,1338 artifact hashes,0API/GPU;section7)
- `paper/research/CODEX_PROGRESS_2026-11-19_GENERATIVE_BINDING_HYPOTHESIS_ZH.md` (latest literature/evidence synthesis;
  CoSec and seven neighboring classes; fixed-pool capacity and negative spatial/repair controls;
  generative instance/role binding proposed, not validated; no new experiment/API/GPU; section6)
- `paper/research/CODEX_PROGRESS_2026-11-19_EXPRESSION_FACTORIAL_ZH.md` (latest executed mechanism pilot;
  old shared sets32/32 but occurrences25/32,11 missing copies; guarded compiler256/256;
  eight classical arms32 sources, independent OFF relations32/32 vs shared31/32 after dots;
  same4-candidate partial oracle20/32 both,8-candidate21/32; no primary interaction/learned gain;
  5 direct ELK wrapping faults plus1 SVG export fault,45 tests,512 gallery checks,0API/GPU; section7)
- `paper/research/CODEX_PROGRESS_2026-11-19_RELATION_HYPOTHESIS_BRIEF_ZH.md` (latest user-requested research decision;
  CoSec verified, nine related-work classes; expression/layout interaction hypothesis and falsification gates;
  classic ties and semantic capacity limits retained; no new experiments/API/GPU/training; section6)
- `paper/research/CODEX_PROGRESS_2026-11-19_M3_RESUME_TABLE_ZH.md` (latest executed audit and table repair;
  missing8 read,63022 new records,selected58/58 total273566;old50 reused,107 shards still unverified;
  unchanged761 release reuse;26 historical spatial records replayed,not official/SOTA;
  candidate cap != equal cost,explicit published-score mix rejected;51 tests,1-page PDF,0API/GPU;section6)
- `paper/research/CODEX_PROGRESS_2026-11-19_COSEC_HYPOTHESIS_DECISION_ZH.md` (latest user-facing synthesis;
  CoSec small-expert decoding distinguished from object-level expression/layout learning;
  H1 natural interaction and H2 learned gain separated; eight work classes and matched controls;
  classic ties retained, no new experiment/API/GPU/training or SOTA; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_M3_RELEASE_AUDIT_ZH.md` (latest executable release audit;
  50/58 files,210544 records;8 time-budget skips,107 shards unverified;25 tests,0API/GPU;
  public test3038 vs paper1699, text497 vs401: published-score direct ranking blocked in exported gate;
  761 Mermaid image-to-code test rows reuse SFT code,3 raw equal witnesses;not checkpoint contamination proof;
  497 text rows share test image-task code;extended_summary preserves analyzer failure;section8)
- `paper/research/CODEX_PROGRESS_2026-11-19_COSEC_RESEARCH_POSITION_ZH.md` (latest user-requested positioning;
  nine related-work classes, evidence-limited expression/layout interaction hypothesis;
  classic controls and negative results retained, no validated learning gain/SOTA;
  no new experiments/API/GPU; natural-opportunity and same-action-domain gates; section8)
- `paper/research/CODEX_PROGRESS_2026-11-19_FONT_TIMING_ZH.md` (latest native baseline correction;
  same font directives before vs after activity body: minimum14 vs11, replicated in2 synthetic+2 exposed sources;
  10 synthetic+12 new/6 cached real conditions; classic10 partial-font7->8,not learned/full quality;
  28 tests,36 browser checks,0API/GPU; no further tuning on these10; section8)
- `paper/research/CODEX_PROGRESS_2026-11-19_M3_CLASSIC_ZH.md` (latest classic controls and CoSec synthesis;
  exposed10,42 new+10 cached native outputs,52/52 rendered; partial font6->7/10,not full quality;
  activity min-font directives incomplete and one note-attachment metadata false-reject candidate;
  9 tests,104 browser checks,0API/GPU/training; interaction learning remains hypothesis; section8)
- `paper/research/CODEX_PROGRESS_2026-11-19_M3_NATIVE_ZH.md` (latest native M3 coverage;
  all188 PlantUML syntax passes, five compiler families; old scope excludes all49 CLASS/all4 SEQUENCE;
  pinned runtime restored,10 hash-selected native renders,12 tests,20 browser checks;
  4/10 exploratory font shortfalls, no quality/SOTA/source-isolation claim,0API/GPU; section8)
- `paper/research/CODEX_PROGRESS_2026-11-19_SOURCE_RICHNESS_ZH.md` (latest output-blind source screening;
  600 manifest-filtered papers,598 parsed/2 failures; no rich-arrow/aux-label/explicit-port strata;
  32 selected across four strata,16 quota shortfalls retained; rank-subgraph correction leaves IDs unchanged;
  10 tests,105 additional exposure JSONs zero overlap,compiled one-page diagnostic,0API/GPU/layouts; section8)
- `paper/research/CODEX_PROGRESS_2026-11-19_EDGE_CONTRACT_ZH.md` (latest executable compiler audit;
  47 exposed sources/682 edges,DiagramGen edge-subset8/15 vs Text2Arch32/32;
  20 marker differences,2 missing external labels,14 visible but unbound labels;7 native-input fallbacks;
  47 byte-identity exports,21 tests,188 browser checks,0API/GPU/layouts,no SOTA/full-fidelity; section8)
- `paper/research/CODEX_PROGRESS_2026-11-19_HYPOTHESIS_REASSESSMENT_ZH.md` (latest user-requested synthesis;
  CoSec and nine related-work groups, revised hypothesis after label39/39 saturation;
  expression-layout interaction remains proposed/untrained; semantic pool19/23 capacity failure kept separate;
  falsification gates and classical controls specified,0 new experiments/API/GPU,no SOTA; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_LABEL_ATTACHMENT_ZH.md` (latest local diagnostic;
  32 exposed sources/288 browser measurements,9 labelled sources/39 labels;
  horizontal ELK39/39,vertical38/39; partial+font portfolio remains23/32, no new learned opportunity;
  v1 bidirectional inventory false rejects preserved,v2 all288 supported;32 tests+5 browser controls,
  92 gallery checks,0API/GPU/training,no SOTA; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_COSEC_EVIDENCE_DECISION_ZH.md` (latest user-requested synthesis;
  corrected compact controls partial+12px13->18->23/32, geometry26 unchanged, classical not novel;
  Graphviz contact-tolerance correction3->17/32, curves3 unsupported; old outputs retained;
  CoSec/diagram/learning/confluent neighbors and falsifiable encoding-layout interaction proposal;
  no new model experiments/API/GPU, no learned gain/SOTA; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_CANVAS_DIRECTION_ZH.md` (latest classical control/calibration;
  32 sources,96 new layouts+32 cached,128 browser measures; true ellipse normals remove60 false flags;
  fixed1200x800/font12 partial pass11->13/32,p=.5,geometry26 unchanged;6 geometry+13 font residuals;
  59 tests+5 browser controls,0API/GPU/training,no SOTA; section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-19_SOURCE_CONTAINERS_ZH.md` (latest container regression and hypothesis;
  source groups3/3,7 containers restored; partial contract23->26/32, geometry unchanged26/32;
  35 layouts,111 targeted tests,35 browser measurements with3 screenshot timeouts retained;
  fixed-canvas relation/geometry interaction remains untrained, no SOTA/API/GPU; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_COSEC_SYNTHESIS_ZH.md` (latest user-requested research synthesis;
  CoSec/diagram generation/learned optimization/readability neighbors verified;
  proposed semantic-conditioned geometry/visual-encoding interactions, NOT trained or validated;
  strong-reader32 saturated and container contract incomplete; no new experiments/API/GPU; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_LABEL_IDENTITY_ZH.md` (latest CPU repair;39/39 labels bound,
  all32 baseline visuals unchanged; pool completion27->30->32 via identity then exact batching;
  kernel8 x3 median13.1x only, no new quality gain: native26/32 vs four controls27/32;
  canonical reader native32/32 saturated; case11 source containers missing;94 tests,0API/GPU; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_COMPLETION_TRANSFER_ZH.md` (latest CPU controls;32 new sources/six arms,
  native26/32 vs greedy/forward/coordinate/joint27/32 proxy-valid, no significant forward gain;
  3 verified K3,3 witnesses across47 sources; zero-crossing impossible under independent-edge contract;
  5 label-identity fallbacks,192-image gallery,36 tests,0API/GPU/training; no SOTA; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_COSEC_HYPOTHESIS_ZH.md` (latest user clarification/research decision;
  CoSec ISSTA2024 verified; completion-aware spatial specialist remains proposed, not trained;
  predicate audit14/15 and terminal four-arm geometry9/15 all, one local gain/no new full-valid;
  RoutePlacer/NeuroLogic added as direct mechanism controls; no new API/GPU; section4 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_VENUE_DECISION_ZH.md` (latest user-requested decision summary;
  latest six-arm15 still0 joint gain; interaction-supervised spatial edits remain proposed, not trained/SOTA;
  10 near-neighbor groups and matched supervision gates; no new experiments/API/GPU; section4 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_COUPLED_DOMAIN_ZH.md` (latest run; two-node/cross-side native DOT15 six arms,
  geometry9/15 all,0 joint gain;53/126 pools complete,67 geometric rejects,6 failures;
  159 energies verified; one coordinate proxy gain8->7 rejected for new overlap;24 tests,98-image two-width gallery;
  v1 immutable-save failure preserved,v2 complete,0API/GPU; no training/SOTA; section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_PAPER_POSITIONING_ZH.md` (latest decision; user-requested 20-minute paper audit,
  joint-motion15 still0 joint gain; proposed interaction-supervised spatial edits NOT validated;
  VISTA/GeoSVG/SciForma and NeurIPS2021 LNS/ICML2023 CL-LNS overlap made explicit;
  no new experiments/API/GPU/code changes; mechanism gate before training; section4 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_JOINT_MOTION_COVERAGE_ZH.md` (latest round; native DOT15 position/port 2x2 ties14 supported,
  geometry9/15 all arms,118/126 pools,0 joint gain; cross-family13 groups34 smoke32 render/2 dispatch failures;
  sequence5 constructed controls0->5/5,all11 fixtures149 messages preserved,126 tests,0API/GPU;
  two production sources archived before post-run fixes; no SOTA/learning gain; section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_BINDING60_JOINT_LAYOUT_ZH.md` (latest round;60 exposed sources reviewed,
 13 binding self-attributions,7 local-contract usable/40 partial/13 quarantined,0 repairs so training gate NOT passed;
 user redirects to joint positions/ports/routes: strong classical overlap and 2x2 plan,not yet run;
 11 tests,0API/GPU/new layouts,no SOTA; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_RESEARCH_DIRECTION_ZH.md` (latest research decision; 23-paper review plus ELK,
  new VISTA/EvoDiagram/interaction and structured-learning overlap; prioritize instance-binding/compositional generation hypothesis,
  not RSI or unproven spatial search; 60-case attribution gate then matched-data 2x2 training, not yet implemented;
  0 new experiments/API/GPU, no SOTA; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_RASTER_CALIBRATION_ZH.md` (latest round; all48 cached layouts x3 controls,
  invisible connectors still vector-pass39/48; necessary pixel gate rejects48/48 without rejecting originals;
  geometry-only paint guard152 conditions incl8 controls, partial-edge loss still outside scope;
  14 tests,144-image two-width gallery,diagnostic TeX compiled,0API/GPU/new layouts; no SOTA,section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_SPATIAL_LEARNING_ZH.md` (latest round; literal coverage4/72269 and1/7006,
  new Qwen8B draft16/16, critic8 complete/2 truncated/6 uncalled under time cap;26 calls,1274s terminal GPU,0API;
  no repair comparison or training gain; separate graph semantics from proposed spatial readability learning;
  GeoSVG-RL/SciForma/SciFlow overlap audited,42 tests; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_METHOD_DECISION_ZH.md` (latest audit; no new experiments;
  separates implemented checks from unvalidated repair-scope policy, no stable SOTA/training gain;
  retain strong ELK, stop old fixed-pool tuning, require matched gated rewrite controls; section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_OBJECT_ACTIONS_ZH.md` (latest round;16 real Qwen8B calls,
  matched second rewrite EdgeF1 .4870 vs object0/8 due bare-array transport; frozen failures retained;
  post-hoc outer-wrap8/8 executes, one case branch0->3/3 but redundant edges/group errors remain, no SOTA;
  81 tests,24 renders,271s terminal GPU/0API; section7 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_QWEN8B_FEEDBACK_ZH.md` (latest round;24 real Qwen8B calls,
  same-diagnostic rewrite EdgeF1 .4870 vs patchv1 .0000/v2 .2173; parse8/0/3 of8, no SOTA;
  placeholder5->0 but contracts fail; branch3 still missing, scope deletion and6 duplicate edges audited;
  56 tests,33 renders,2 terminal GPU jobs496s/0API; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_QWEN8B_SCOPE_ZH.md` (latest round; Qwen3-8B32 calls/8 exposed sources,
  DOT/flat/scope EdgeF1 .3851/.5355/.2008, parse7/8/3; flat gain explained by syntax and label-only effects,
  scope rejected, 25 rendered/25 tests, Slurm29419000 completed979s/0API; no SOTA, section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_NATIVE_PROGRAM_CONTRACT_ZH.md` (latest round; lossless native transport600/600,
  shared isolated compile127/150 and166 pages;126/127 identical first frames, random-color case seeded2/2 identical;
  caller-scoped patches not learned/semantic-certified,59 tests,DS balance unavailable,0paid; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_NATIVE_COVERAGE127_ZH.md` (latest round; native references53->127/150,
  74 recovered/0 regressions, cache1848 hashes frozen; 9/9 white cases share the non-graph-empty prompt directive;
  raw000 missing cross-group edges before routing,51 tests,0API/GPU; no generation/SOTA gain; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_CORE_CLAIM_REVIEW_ZH.md` (latest explanation; problem/implemented/proposed separated,
  no stable strong-baseline gain; stop fixed-pool tuning, test error-driven repair domains against equal-rights rewrite;
  verified cached CSV/empty audit and nearest primary sources, no new experiment/API; section6 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_BENCHMARK_COVERAGE_ZH.md` (latest round; DiagramGen150 native coverage53,
  91 missing TeX dependencies; cached148 has9 empty/white false passes, nonempty gate139->130;
  gate fixed,44 tests,3 visual pairs, expanded-input protocol confirmed; no model gain/API; section7)
- `paper/research/CODEX_PROGRESS_2026-11-18_PROBLEM_METHOD_DECISION_ZH.md` (latest review; problem/algorithm/evidence separated:
  no stable SOTA or joint-training gain; stop fixed-pool tuning, scoped rewrite still untested;
  verified nearest-work distinctions, no new experiments/API; section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_SCOPE_PROGRAM_ZH.md` (latest round; scope-indexed compiler and paired rewrite runner:
  flat/scoped native95/95 each,190 output checks,59 tests; exposed train8/32 calls frozen but0 paid;
  DS uppercase key401, mixed-case balance unavailable; use v2 after funding, no generation gain; section8)
- `paper/research/CODEX_PROGRESS_2026-11-18_INSTANCE_EXPRESSIVITY_ZH.md` (latest round; native parser/pool factorial:
  instance union EdgeF1 .4134 vs old .4144; even arbitrary-label subgraph oracle cannot express19/23 targets;
  768 output checks,184 MILPs/10 timeouts,39 tests,0API/GPU; stop fixed-pool training, section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_PARTIAL_ALIGNMENT_ZH.md` (latest round; partial teacher/loss:
  order-stable48/48 vs point21 changes, global EdgeF1 .4095/.4079 vs union .4144, no stable gain;
  18 local fits,624 output checks,49 tests,0API/GPU; integer decoder continuation; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_MATCHED_CONTROLS_ZH.md` (prior round; equal-candidate dev24:
  union EdgeF1 .4144, native independent .4082/structured .4071; teacher/loss factorial no gain;
  48 train images/47 papers,1248 output checks,35 tests,0API/GPU; weak teacher mismatch; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-18_SEMANTIC_CONTRACT_ZH.md` (prior round; native dev24:
  independent EdgeF1 .4117 vs structured .4082, no joint gain/SOTA; target quotient changes41/96;
  identity preservation is not accuracy,21 tests,0API/GPU; section8 handoff and section7 proposed pivot)
- `paper/research/CODEX_PROGRESS_2026-11-16_SEMANTIC_AUDIT_ZH.md` (latest round; official cached12:
  11 parsed,8 normalized-label graph-isomorphic; metric order-sensitive6/11 confirmed by22 actual DOT pairs;
  8 tests,0API/GPU/training, no changed predictions or SOTA; section5 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-13_JUNCTION_TRANSFER_ZH.md` (latest round; source-filtered Text2Arch16:
  shared relation10->16/16, turn10/16, strong independent ELK16/16; geometry15/16 both, no SOTA;
  48 layouts,92 annotation exports,66 tests,140 browser checks,0API/GPU; section8 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-13_JUNCTION_CONTRACT_ZH.md` (prior round; canonical X/T/dot port recovery:
  SVG partition bug isolated; all8 annotation controls, minimum dots ties turn heuristic4/8 vs before1/8;
  4 wrong-port cases remain infeasible,65 tests,0API/GPU; 2 underlying exposed cases,not SOTA; section8)
- `paper/research/CODEX_PROGRESS_2026-11-13_EXPLICIT_PORTS_ZH.md` (prior round; fixed source-port compiler:
  all15 paired29/30 complete, padding failure retained; follow-up2x2 all8 complete, explicit ports64/64;
  geometry still fails, classic ELK capability not novelty/SOTA; 54 tests,0API/GPU; section8)
- `paper/research/CODEX_PROGRESS_2026-11-13_EXPANSION_PORTS_ZH.md` (prior round; all15 domain expansion:
  18 outputs, policies8/8/55 router calls; one partial geometry gain but record named ports0/21 vs source21/21;
  no new full-valid/SOTA result, 48 tests, no API/GPU; fix explicit port contract before training; section8)
- `paper/research/CODEX_PROGRESS_2026-11-13_JOINT_MECHANISM_ZH.md` (prior round; all15 route-label mechanism:
  14 supported, joint MILP ties one/eight-start coordinate on all14; tight finite-pool bounds14/14,
  no new strict pass, 42 outputs, 38 tests, no API/GPU; expand candidate freedom, not train selector; section9)
- `paper/research/CODEX_PROGRESS_2026-11-13_GLYPH_CONTRACT_ZH.md` (prior round; native glyph15 x2 preserved;
  shape-aware endpoint recovery10->14/15 independent,13->14/15 star; 1 unsupported, crossings remain;
  fixed-source glyphs NOT text-only/SOTA, 32 tests, no API/GPU; section9 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-13_CROSS_PROTOCOL_ZH.md` (prior round; cached official12 classic
  layout11/12 vs Graphviz7/12, SAME semantic F1; DiagramGen DOT15 repaired projection12/15 vs8/15;
  old IR errors11/15, full shape/group/label fidelity still missing; 74renders, no API; section9 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-13_NATIVE_PORTS_ZH.md` (prior round; damaged ELK baseline corrected:
  same-compiler native endpoints29/32 vs reanchored12/32; native-star30/32, ordered28/32;
  classical two-backend development portfolio32/32 with34 renders, NOT novel/SOTA; section9 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-12_TRANSFER32_ZH.md` (prior round; frozen transfer32 seven arms:
  combined28/32, self-loop metric erratum29/32, post-hoc port guard30/32; strongest star27/32,
  no significant gain over strongest structural baseline, no E2E SOTA/training; section9 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-12_VISIBLE_REPAIR_ZH.md` (prior round; real-SVG direction and
  single-star ablations28; post-hoc combination11/12 predicted and14/16 gold IR, not SOTA;
  parser v2 metadata audit82, browser canvas correction and provisional TeX; section10 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-12_PROTOCOL_PAIR_ZH.md` (prior round; corrected official checkpoint
  protocols24 complete, training-prefix EdgeF1=.7963 on12; fixed-IR joint probe7->8/12, not significant;
  abstract64 joint-flow solver ties fixed-path exact; no training, all jobs ended; section9 handoff)
- `paper/research/CODEX_PROGRESS_2026-11-12_ZH.md` (prior round; official-metric replay, typed-channel v1-v3,
  transfer16 complete; all GPU jobs ended, attempt3 quarantined for tokenizer failure;
  v4 CPU prompt checks12/12 passed but not generated; read sections 8-10 before new experiments)
- `paper/research/CODEX_PROGRESS_2026-11-11_ZH.md` (prior round; 32-output model visual review,
  four baseline comparisons, label-scope defect, and next steps; not human annotation)
- `paper/research/CODEX_PROGRESS_2026-11-05_ZH.md` (latest measured experiments; sections 9 onward cover
  prospective32, export-identity audit, DS paired12 budget/results, and the current handoff)
- `paper/research/CLAUDE_CODE_PROGRESS_2026-11-02_ZH.md` (prior A+B story, human calibration,
  and end-to-end experiment plan; sections 8 and 12-13)
- `paper/drafts/reader_semantics_2026_11_02/README.md` (current paper draft and claim-evidence map)
- `paper/research/CLAUDE_CODE_HANDOFF_2026-11-02_ZH.md` (method, code map, literature boundary)
- `research/CURRENT_RESEARCH_GOAL.md`

The handoff separates implemented classic algorithms, measured development results,
negative evidence, and the proposed but untrained repair model. Preserve that boundary.
Use `research/.venv312/bin/python`; system Python lacks NetworkX and skips topology features.
Do not overwrite frozen experiment directories or relabel exposed samples as held-out.
While a frozen run is in progress, do not add or edit any `.py`/`.mjs` under
`research/scripts/` or `dataset_build/`: workers check the source hash and will fail.
The working tree contains extensive pre-existing changes and unrelated presentation files.
Do not reset, clean, stage everything, disclose credentials, or start paid benchmark/GPU
batches without a concrete budget. Begin with the local P0 audit and evaluation tasks.
At the end of each round, write `paper/research/<AGENT>_PROGRESS_<date>_ZH.md` with actual
artifacts, failure denominators, blockers, and a handoff section, then update the first
entry above in both files.

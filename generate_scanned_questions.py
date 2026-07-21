from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


TOTAL_PER_DOMAIN = 4000
TOTAL_QUESTIONS = 24000
QUESTIONS_DIR = Path("scanned")


@dataclass(frozen=True)
class Target:
    short: str
    file_function: str
    entrypoint: str
    call_path: str
    values: str
    control_hint: str
    validation_focus: str


@dataclass(frozen=True)
class Vector:
    title: str
    question_focus: str
    exploit: str
    invariant: str
    impact: str


@dataclass(frozen=True)
class Domain:
    name: str
    controls: tuple[str, ...]
    states: tuple[str, ...]
    targets: tuple[Target, ...]
    vectors: tuple[Vector, ...]


DOMAIN_1 = Domain(
    name="pool-math-liquidity",
    controls=(
        "`amountSpecified` near sign, zero, and `int128` edge cases",
        "`zeroForOne`, `recipient`, and `priceLimitX64` near the live marginal price",
        "a thin-bin state prepared by one or two public precursor swaps",
        "standard-token decimal asymmetry such as 6/18 or 6/6 pairs",
        "public router settlement that reaches the pool callback path",
        "share vectors concentrated around the active bin and its neighbors",
        "repeated exact-output attempts that accumulate rounding residue",
        "timing around a just-moved cursor or a just-paused pool",
    ),
    states=(
        "the active position sits exactly at the start of a bin segment",
        "the active position sits exactly at the end of a bin segment",
        "the current bin is effectively one-sided on one token leg",
        "protocol and admin fee accumulators are already non-zero",
        "a preparatory user action moved `curBinIdx` or `curPosInBin` immediately before exploitation",
    ),
    targets=(
        Target(
            short="pool swap settlement",
            file_function="metric-core/contracts/MetricOmmPool.sol::swap -> _executeSwap",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap -> _getBidAndAskPriceX64 -> SwapMath.midAndSpreadFeeX64FromBidAsk -> _executeSwap -> metricOmmSwapCallback -> IncorrectDelta",
            values="scaled bin balances, `protocolFeeAmount`, `curBinIdx`, `curPosInBin`, and the output token transfer",
            control_hint="This path is the load-bearing spot where trader-controlled direction, limits, and callback settlement meet the bin math.",
            validation_focus="Build a Foundry pool harness that snapshots slot0/slot1 before and after the trade and asserts pool balances plus callback deltas match the returned swap deltas.",
        ),
        Target(
            short="bid-ask to mid conversion",
            file_function="metric-core/contracts/libraries/SwapMath.sol::midAndSpreadFeeX64FromBidAsk",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap -> _getBidAndAskPriceX64 -> midAndSpreadFeeX64FromBidAsk -> internal swap path",
            values="`midPriceX64`, `baseFeeX64`, and every later gross-input or fee computation derived from them",
            control_hint="The attacker cannot forge oracle admin data, but can choose swap timing and direction exactly when the live quote is near a boundary that makes ceil/floor matter.",
            validation_focus="Drive the pool with edge-case bid/ask pairs from a test price provider and compare the implied mid/baseFee against downstream token movement and fee accounting.",
        ),
        Target(
            short="price-limit interpolation",
            file_function="metric-core/contracts/libraries/SwapMath.sol::calculatePriceAtBinPosition and calculateBinPositionAtPrice",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap -> analytical/bin-step target selection -> calculatePriceAtBinPosition / calculateBinPositionAtPrice",
            values="the terminal bin position, the effective stop price, and the amount paid out before the price limit is supposed to halt execution",
            control_hint="This is the exact branch that decides whether a public swap stops inside the current bin or crosses farther than the user-supplied limit intended.",
            validation_focus="Use a deterministic bin harness with fixed lower/upper prices and assert the terminal position chosen from the limit matches the position implied by the output actually granted.",
        ),
        Target(
            short="buy-token0 analytical target",
            file_function="metric-core/contracts/libraries/SwapMath.sol::computeAnalyticalTargetPosForBuyToken0",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap exact-input or exact-output zeroForOne=false path -> analytical target computation for token0 output",
            values="the analytical target position, the implied average price, and the token0 amount the pool releases",
            control_hint="A trader can force the library into extreme but valid public states by choosing input size, direction, and thin-bin inventory distribution.",
            validation_focus="Cross-check the analytical target against a slower stepwise reference model and assert the pool never outputs more token0 than the discrete bin curve permits.",
        ),
        Target(
            short="buy-token1 analytical target",
            file_function="metric-core/contracts/libraries/SwapMath.sol::computeAnalyticalTargetPosForSellToken0",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap zeroForOne=true path -> analytical target computation for token1 output",
            values="the computed final position, `feeExclusiveInputScaled`, and the token1 released from active and crossed bins",
            control_hint="This branch is sensitive to rounding because public traders can choose exact-input and exact-output shapes that pin the solution near a crossing threshold.",
            validation_focus="Compare analytical and brute-force bin stepping under the same public swap and assert they agree on both the final cursor and the amount of token1 paid out.",
        ),
        Target(
            short="liquidity mint path",
            file_function="metric-core/contracts/libraries/LiquidityLib.sol::addLiquidity",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::addLiquidity",
            call_path="addLiquidity -> LiquidityLib.addLiquidity -> positionBinShares/binTotalShares/binTotals update -> modify-liquidity callback",
            values="`positionBinShares`, `binTotalShares`, `binTotals`, and the native token amounts pulled from the payer",
            control_hint="The attacker controls the share vector, owner/salt choice, and the timing of add-liquidity relative to the active cursor and existing LP balances.",
            validation_focus="Exercise one-sided and active-bin mints with repeated public deposits and assert scaled balances, total shares, and callback token pulls remain mutually consistent.",
        ),
        Target(
            short="liquidity burn path",
            file_function="metric-core/contracts/libraries/LiquidityLib.sol::removeLiquidity",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::removeLiquidity",
            call_path="removeLiquidity -> LiquidityLib.removeLiquidity -> binTotals decrement -> native token transfers to owner",
            values="the amount removed per bin, the surviving share balance, and the relationship between scaled balances and native transfers",
            control_hint="A public LP can repeatedly burn from edge bins, paused pools, and partially empty positions to stress floor rounding and minimal-liquidity rules.",
            validation_focus="Model repeated mint-burn cycles and assert no LP can withdraw more native token value than their proportional scaled claim even when the pool is paused.",
        ),
        Target(
            short="transient reentrancy guard",
            file_function="metric-core/contracts/utils/MetricReentrancyGuardTransient.sol::_nonReentrantBefore/_nonReentrantAfter",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::{swap,addLiquidity,removeLiquidity}",
            call_path="public pool action -> transient lock set -> internal execution -> transient lock clear",
            values="the active action id, callback authority, and the guarantee that no stale transient state survives a revert or nested user-triggered path",
            control_hint="The attacker can only use public pool and router entrypoints, but can chain them in one transaction and force reverts through callbacks or extension hooks.",
            validation_focus="Build nested multicall and callback scenarios that revert at different depths and assert the transient lock and action id always reset to the safe empty state.",
        ),
        Target(
            short="EXTSLOAD state decoding",
            file_function="metric-core/contracts/libraries/PoolStateLibrary.sol::{_slot0,_slot1,_slot2,_binState,_positionBinShares}",
            entrypoint="metric-periphery/contracts/common/MetricOmmPoolStateView.sol and metric-periphery/contracts/lens/MetricOmmPoolDataProvider.sol",
            call_path="public view helper -> PoolStateLibrary slot calculation -> extsload decode -> quoter/depth consumer",
            values="packed slot0 fields, bin balances, notional-fee accumulators, and position-share reads consumed by live integrations",
            control_hint="An attacker can move live pool state with a public swap just before an integration or quoter reads EXTSLOAD-decoded state.",
            validation_focus="Assert every public state-view decode matches direct storage expectations across boundary bins, negative indices, and non-zero fee accumulators.",
        ),
        Target(
            short="depth and quote lens",
            file_function="metric-periphery/contracts/lens/MetricOmmPoolDataProvider.sol::getLiquidityDepth and distanceFromProvidedPriceX64",
            entrypoint="metric-periphery/contracts/lens/MetricOmmPoolDataProvider.sol::{getLiquidityDepth,distanceFromProvidedPriceX64}",
            call_path="public lens call -> PoolStateLibrary reads -> derived depth or distance values used by routers/integrators",
            values="quoted available depth, distance from provided price, and any integration decision taken from those values",
            control_hint="This is a public medium-severity surface where a user can front-run a consumer that trusts the lens too closely before executing a real swap.",
            validation_focus="Compare lens outputs against an actual immediately-following pool execution and flag any divergence large enough to induce a loss-making trade above contest thresholds.",
        ),
    ),
    vectors=(
        Vector(
            title="rounding desynchronization",
            question_focus="two reachable math branches round in opposite directions and stop agreeing on the same terminal state",
            exploit="Push the public flow into an edge condition where ceil/floor decisions desynchronize price, position, and payout accounting.",
            invariant="A reachable user flow must conserve value across scaled math, native transfers, and the final cursor location.",
            impact="High/Critical direct loss through swap-conservation failure or LP principal leakage.",
        ),
        Vector(
            title="price-limit bypass",
            question_focus="a public user-supplied price limit is accepted syntactically but not enforced at the exact point the payout is decided",
            exploit="Use a limit that should stop inside the current bin and see whether execution crosses farther before accounting halts.",
            invariant="The pool must never settle output at a worse marginal price than the user-specified reachable limit.",
            impact="High direct user loss from bad-price execution or over-delivery past the allowed limit.",
        ),
        Vector(
            title="fee-split drift",
            question_focus="spread or notional fees are computed from one representation while balances are updated in another",
            exploit="Accumulate many publicly repeatable operations until the rounding residue shifts protocol, admin, or LP fee ownership.",
            invariant="Every unit of spread/notional fee must be accounted for exactly once between LPs, protocol, admin, and trader settlement.",
            impact="Medium/High protocol-fee loss or LP-fund leakage above Sherlock thresholds.",
        ),
        Vector(
            title="scaled-native mismatch",
            question_focus="scaled internal accounting and native ERC20 transfer amounts drift apart under a reachable decimal or conversion edge case",
            exploit="Choose a legitimate token-decimal combination and public action size that forces native conversion to disagree with scaled conservation.",
            invariant="Native token transfers must match scaled state deltas after applying the documented multiplier and rounding rules.",
            impact="High direct loss of principal or pool insolvency in standard ERC20 pools.",
        ),
        Vector(
            title="cross-bin overstatement",
            question_focus="crossing logic counts output from one bin while charging input as if a different terminal position had been reached",
            exploit="Drive the active cursor across a thin edge so one branch advances the bin while another still prices against the previous state.",
            invariant="For every crossed bin, input charged and output granted must come from the same final per-bin state transition.",
            impact="Critical direct loss if a trader can repeatedly extract more output than bin reserves allow.",
        ),
        Vector(
            title="dust-share asymmetry",
            question_focus="the dust floor or minimal-liquidity rule applies differently to mint and burn paths",
            exploit="Create or unwind tiny but valid public positions until share rounding grants value that a symmetric path would not.",
            invariant="Minimal-liquidity enforcement must never let a reachable LP cycle mint and burn into net-positive value extraction.",
            impact="Medium/High LP-principal loss or unusable liquidity operations that break core functionality.",
        ),
        Vector(
            title="paused-withdraw inconsistency",
            question_focus="the contract intentionally permits withdrawals while paused, but some reachable branch still depends on active-swap assumptions",
            exploit="Pause the pool through the scoped factory rules, then burn liquidity from a state that still carries active-swap accounting assumptions.",
            invariant="A paused pool must remain solvent and withdrawable for honest LPs without reusing swap-only assumptions.",
            impact="Medium broken core functionality or constrained loss of LP funds above contest thresholds.",
        ),
        Vector(
            title="callback underpayment acceptance",
            question_focus="the callback debt check is reachable but can be satisfied with the wrong token amount, wrong side, or stale context",
            exploit="Reach the callback with a public flow that causes the pool to accept settlement inconsistent with the signed deltas.",
            invariant="The callback path must reject every underpayment, side mismatch, or stale-context payment before state is finalized.",
            impact="High direct loss from underpaying the pool or reusing stale settlement authority.",
        ),
        Vector(
            title="state-view divergence",
            question_focus="public EXTSLOAD-derived state no longer matches the pool layout that live integrations rely on",
            exploit="Move the pool into a valid public state where slot decoding, key derivation, or sign handling returns a materially wrong read.",
            invariant="Every public view that powers routing or risk checks must decode exactly the same state that production logic uses.",
            impact="Medium integration-driven loss-making execution or broken pool UX above Sherlock thresholds.",
        ),
        Vector(
            title="transient-state reuse",
            question_focus="a revert or nested public call leaves transient state reusable by the next reachable action in the same transaction",
            exploit="Cause a mid-flight revert and immediately invoke another public action that should have seen a clean transient context.",
            invariant="No reachable revert path may leave an action id, callback authority, or lock flag active for the next user-controlled step.",
            impact="High direct loss if stale transient authority can redirect payment or bypass action isolation.",
        ),
    ),
)


DOMAIN_2 = Domain(
    name="factory-deployment-config",
    controls=(
        "permissionless `createPool` calldata for token ordering, salt, and initial bin arrays",
        "mixed-decimal token pairs and initial per-share amounts near scaling boundaries",
        "extension arrays, extension orders, and `extensionInitData` lengths",
        "`adminSpreadFeeE6`, `adminNotionalFeeE8`, and `adminFeeDestination` values that appear within documented caps",
        "`priceProvider`, `priceProviderTimelock`, and immutable-vs-mutable provider mode selection",
        "`nonNegativeBinDataArray` and `negativeBinDataArray` packed with edge-case lengths or fee fields",
        "repeated public pool-creation attempts that reuse salts, tokens, or provider identities",
        "public `collectPoolFees` timing while a pool has fresh surplus or just crossed bins",
    ),
    states=(
        "the pool uses a 6/18 token pair with non-zero initial liquidity per share",
        "the bin arrays populate only one side of the curve or leave one side empty",
        "the packed bin arrays sit near the documented 128-entry safety boundary",
        "the provider is mutable and uses a finite timelock instead of the immutable mode",
        "both protocol and admin fees are non-zero from the first block of pool life",
    ),
    targets=(
        Target(
            short="factory pool creation",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> _validatePoolParameters -> _getScaleMultipliers -> _unpackAndValidateBinStates -> ValidateExtensionsConfig -> deploy",
            values="token ordering, price-provider binding, fee configuration, bin topology, registry identity, and initial scale multipliers",
            control_hint="This is the only permissionless deployment entrypoint in scope, so every in-scope creation bug has to start here.",
            validation_focus="Build Foundry create-pool tests that assert the deployed pool immutables, factory registry entries, and live swap behavior all agree with the user-supplied creation params.",
        ),
        Target(
            short="pool-parameter validation",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::_validatePoolParameters",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> _validatePoolParameters -> deploy-time state binding",
            values="the legitimacy of admin values, fee caps, token pair ordering, provider tokens, and pool setup assumptions",
            control_hint="Any validation gap here lets a fully public caller mint a pool shape the rest of the system later trusts as safe.",
            validation_focus="Generate malformed but standard-ERC20 pool configs and assert every one that would later break swap/liquidity safety is rejected before deployment.",
        ),
        Target(
            short="scale-multiplier derivation",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::_getScaleMultipliers",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> token metadata lookup -> scale multiplier derivation -> initial scaled amount computation",
            values="token scale multipliers, initial scaled per-share amounts, and later native/scaled conversion invariants",
            control_hint="A permissionless caller can choose any standard token pair, so decimal edge cases must be safe without an allowlist.",
            validation_focus="Deploy pools against mock standard ERC20s with varied decimals and assert every later add/swap/remove path preserves native-to-scaled consistency.",
        ),
        Target(
            short="bin-data unpacking",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::_unpackAndValidateBinStates and metric-core/contracts/libraries/BinDataLibrary.sol",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> packed bin arrays -> BinDataLibrary unpack -> initial BinState construction",
            values="per-bin lengths, buy/sell add-on fees, lower/upper bin bounds, and the active curve geometry trusted by swaps",
            control_hint="Public creators fully control the packed bin arrays, so every reachable unpacking edge case is a real deployment risk if validation is incomplete.",
            validation_focus="Fuzz packed bin arrays around fee and length boundaries and assert the resulting live pool curve matches the decoded configuration exactly.",
        ),
        Target(
            short="extension configuration gate",
            file_function="metric-core/contracts/libraries/ValidateExtensionsConfig.sol::validateExtensionsConfig",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> ValidateExtensionsConfig.validateExtensionsConfig -> extension order acceptance",
            values="which hooks are actually enforced, in what order, and whether a pool silently launches without a protection the creator thought was enabled",
            control_hint="This gate decides whether a public pool creation request really wires every declared extension into the correct hook slots.",
            validation_focus="Create pools with duplicate, sparse, and reordered extension orders and assert no reachable configuration can skip a required hook while still deploying successfully.",
        ),
        Target(
            short="extension initialization calls",
            file_function="metric-core/contracts/libraries/CallExtension.sol::callExtension and metric-periphery/contracts/extensions/base/BaseMetricExtension.sol::initialize",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> deploy -> extension initialize loop -> per-extension state activation",
            values="extension-local storage, initialized flags, and whether one pool's configuration can partially activate another pool's protections",
            control_hint="A public creator can choose many extension combinations, so partial-init or wrong-pool initialization must fail closed.",
            validation_focus="Deploy pools with multiple extensions and assert every extension either initializes fully for that pool or causes the whole creation flow to revert.",
        ),
        Target(
            short="deployer parameter binding",
            file_function="metric-core/contracts/MetricOmmPoolDeployer.sol::deploy",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> MetricOmmPoolDeployer.deploy -> MetricOmmPool constructor argument binding",
            values="the constructor salt, token pair, provider mode, admin identity, fee destination, and immutable curve parameters",
            control_hint="The permissionless caller never touches the constructor directly, so any mismatch between factory intent and deployer binding is a deployment-time exploit surface.",
            validation_focus="Compare the factory's stored post-deploy metadata with the pool immutables and emitted `PoolCreated` event for every public creation variant.",
        ),
        Target(
            short="canonical registry identity",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::{idxToPool,poolToIdx,nextPoolIdx}",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> pool index assignment -> registry exposure to routers, quoters, and factory lookups",
            values="the uniqueness of canonical pool identity used by routers, providers, and state-view consumers",
            control_hint="A public caller can spam creation attempts and reuse salts; registry identity has to remain collision-free and canonical under that pressure.",
            validation_focus="Assert no repeated public creation pattern can make two pools share a registry slot or cause a canonical lookup to resolve the wrong address.",
        ),
        Target(
            short="fee-collection path",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::collectPoolFees -> metric-core/contracts/MetricOmmPool.sol::collectFees",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::collectPoolFees",
            call_path="collectPoolFees -> pool.collectFees -> fee split between protocol and admin destinations",
            values="surplus balances, protocol-fee destination amounts, admin-fee destination amounts, and remaining pool solvency",
            control_hint="This is a public callable path, so even a non-admin can time fee collection against active state transitions if accounting is fragile.",
            validation_focus="Trigger swaps and liquidity changes around public fee collection and assert every collected token matches accumulated fee state without touching LP principal.",
        ),
        Target(
            short="deployed fee configuration",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::createPool fee aggregation and metric-core/contracts/MetricOmmPool.sol::setPoolFees",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> protocol/admin fee aggregation -> pool constructor or factory-set fee state",
            values="`spreadFeeE6`, `notionalFeeE8`, fee caps, and the live fee values later consumed by swaps and fee collection",
            control_hint="A permissionless pool creator can choose admin-side fees inside the documented bounds, so aggregation has to stay exact at deployment.",
            validation_focus="Create pools at and around fee boundaries and assert live swap fees plus fee-collection outputs match the configured protocol/admin split exactly.",
        ),
    ),
    vectors=(
        Vector(
            title="binding mismatch",
            question_focus="a field validated in one representation is bound in another, so the deployed pool trades against the wrong assumption",
            exploit="Craft a permissionless pool creation payload whose stored metadata and live behavior no longer agree on token, provider, or fee identity.",
            invariant="Every deployed pool must bind exactly the token pair, provider, fee schedule, and curve the factory accepted.",
            impact="Critical direct loss if a public pool can be created with a mismatched provider or token binding that later misprices swaps or LP accounting.",
        ),
        Vector(
            title="scale overflow or truncation",
            question_focus="decimal-driven scaling is accepted at creation time but later breaks native/scaled conservation",
            exploit="Use a valid standard-token decimal combination and creation payload that pushes initial scaled state into a boundary the runtime math treats differently.",
            invariant="The factory must only deploy pools whose scale multipliers keep all later native/scaled conversions safe and exact within the documented rounding rules.",
            impact="High direct loss or insolvency once live users swap or add liquidity to the malformed pool.",
        ),
        Vector(
            title="bin-topology confusion",
            question_focus="packed bin data decodes into a live curve different from the one that validation or events implied",
            exploit="Build a public create-pool payload where length or fee packing makes runtime swaps traverse a different curve than intended.",
            invariant="The live deployed bin topology must match the validated and emitted packed configuration exactly.",
            impact="High bad-price execution or LP fund loss once the public pool goes live.",
        ),
        Vector(
            title="hook-order hole",
            question_focus="an extension set looks enabled but a reachable order gap or duplicate causes a required hook not to run",
            exploit="Deploy a pool whose extensions initialize successfully while one protection is skipped, shadowed, or reordered on the real swap path.",
            invariant="Every configured hook must execute exactly as declared and in the validated order on live user flows.",
            impact="High direct loss if an allowlist or oracle guard silently fails open on a production pool.",
        ),
        Vector(
            title="partial initialization",
            question_focus="one extension is initialized with live pool state while another fails or binds to the wrong pool",
            exploit="Use a public creation payload that leaves the pool only partially protected but still accepted by the factory and registry.",
            invariant="Pool creation must be atomic across deploy plus extension initialization; partial protection is not a safe deployed state.",
            impact="High direct user or LP loss when later public actions rely on a half-initialized extension set.",
        ),
        Vector(
            title="identity collision",
            question_focus="public creation attempts can make canonical pool identity ambiguous for routers, providers, or state readers",
            exploit="Reuse salts, providers, or equivalent metadata to see whether the factory or deployer treats two distinct pools as the same canonical instance.",
            invariant="Every public pool creation must either revert or register a unique canonical identity consumed consistently across the stack.",
            impact="High if integrations or price providers can be tricked into routing value to the wrong pool.",
        ),
        Vector(
            title="mutable-provider mode confusion",
            question_focus="the factory accepts a provider mode that runtime code interprets differently during later price-provider updates",
            exploit="Choose creation parameters that make the pool think its provider is immutable while factory storage later treats it as mutable, or the reverse.",
            invariant="Provider mutability and update timelock semantics must be fixed and unambiguous from deployment onward.",
            impact="Medium/High bad-price execution or admin-boundary break if the wrong provider can govern live swaps.",
        ),
        Vector(
            title="fee-cap drift",
            question_focus="publicly chosen admin-side fees remain within apparent bounds individually but aggregate unsafely when bound into live pool state",
            exploit="Pick a creation payload whose protocol-plus-admin fee aggregation lands on a runtime edge the swap path handles incorrectly.",
            invariant="Fee caps must hold after aggregation, not merely before, and live fee state must stay within the validated envelope.",
            impact="Medium/High fee leakage or user overcharge above contest thresholds.",
        ),
        Vector(
            title="registry or destination misbinding",
            question_focus="the pool is validly created but later registry lookups or fee destinations point at the wrong address",
            exploit="Cause the factory to store an address relationship that does not match the deployed pool's real control or fee sinks.",
            invariant="Every address the factory later exposes as canonical metadata must belong to the same exact pool instance that was just deployed.",
            impact="High direct loss if fees or governance-sensitive lookups are redirected to the wrong sink.",
        ),
        Vector(
            title="public fee-collection leakage",
            question_focus="a public caller can time fee collection against a state transition that causes the pool to pay out more than accumulated fees",
            exploit="Collect fees immediately after a live trade or liquidity transition and see whether surplus, protocol fees, and LP balances desynchronize.",
            invariant="Public fee collection must extract only already-accrued fees and must never touch LP-owned principal.",
            impact="High direct protocol or LP loss if public callers can trigger over-collection.",
        ),
    ),
)


DOMAIN_3 = Domain(
    name="router-periphery-payments",
    controls=(
        "`multicall` ordering that mixes permit, swap, unwrap, sweep, and refund steps",
        "multi-hop paths with repeated tokens or repeated pools in `exactInput` or `exactOutput`",
        "`zeroForOneBitMap`, `amountInMaximum`, and `amountOutMinimum` around exact-output recursion edges",
        "`msg.value` plus WETH input/output paths with partial native balance already on the router",
        "permit payloads, allowance races, and stale approvals through `selfPermit*`",
        "`owner`, `salt`, and weighted-share vectors through the liquidity adder",
        "extensionData arrays that differ by hop or by liquidity operation",
        "quote or depth reads taken immediately before the user executes the live trade",
    ),
    states=(
        "the first hop pays from the external caller while later hops pay from router-held balances",
        "an exact-output path recurses through a thin intermediate pool",
        "the router already holds leftover WETH or ERC20 from an earlier step in the same transaction",
        "a weighted liquidity add uses cursor bounds that hug the active bin",
        "a quoter result is consumed after a small state-moving transaction but before the user notices",
    ),
    targets=(
        Target(
            short="router multicall dispatcher",
            file_function="metric-periphery/contracts/MetricOmmSimpleRouter.sol::multicall",
            entrypoint="metric-periphery/contracts/MetricOmmSimpleRouter.sol::multicall",
            call_path="multicall -> delegatecall self -> permit/payment/swap primitives",
            values="call ordering, transient callback context, router-held balances, and any step that later sweeps or unwraps value",
            control_hint="Because this uses delegatecall into the same storage and transient context, ordering bugs here can expose value across otherwise safe primitives.",
            validation_focus="Compose multi-step router transactions with intentional mid-flight reverts and assert no leftover token, ETH, or callback authority from one step can be claimed by the next.",
        ),
        Target(
            short="single-hop exact input",
            file_function="metric-periphery/contracts/MetricOmmSimpleRouter.sol::exactInputSingle",
            entrypoint="metric-periphery/contracts/MetricOmmSimpleRouter.sol::exactInputSingle",
            call_path="exactInputSingle -> set callback context -> pool.swap -> metricOmmSwapCallback -> clear callback context",
            values="payer identity, token-to-pay, output minimum enforcement, and clearing of transient callback state",
            control_hint="This is the simplest public swap surface, so any stale-context or wrong-token payment bug here will be easy to weaponize repeatedly.",
            validation_focus="Assert the token paid in callback, the output received, and the cleared callback context always match the single-hop params after both success and revert paths.",
        ),
        Target(
            short="multi-hop exact input",
            file_function="metric-periphery/contracts/MetricOmmSimpleRouter.sol::exactInput",
            entrypoint="metric-periphery/contracts/MetricOmmSimpleRouter.sol::exactInput",
            call_path="exactInput -> hop loop -> per-hop callback context -> pool.swap -> amountIn/out extraction",
            values="path connectivity, hop-local payer changes, hop-local direction bits, and the final output minimum",
            control_hint="The user controls every path component, so path-validation and hop-accounting mistakes are first-class unprivileged exploit surfaces.",
            validation_focus="Use deliberately awkward repeated-token paths and assert each hop's actual input/output matches the path direction and the next hop's expected token.",
        ),
        Target(
            short="recursive exact output",
            file_function="metric-periphery/contracts/MetricOmmSimpleRouter.sol::exactOutput and _exactOutputIterateCallback",
            entrypoint="metric-periphery/contracts/MetricOmmSimpleRouter.sol::exactOutput",
            call_path="exactOutput -> init callback context -> last-hop pool.swap -> callback recursion through prior hops -> final amountIn writeback",
            values="trades-left bookkeeping, callback-mode state, amount-in accumulation, and the token/pool pair paid at each hop",
            control_hint="A public caller can force deep recursion with repeated pools and awkward direction bits, so callback context must remain exact at every hop.",
            validation_focus="Build exact-output paths with multiple hops and repeated pools and assert each recursive callback pays the correct hop and cannot overrun the user's max input.",
        ),
        Target(
            short="WETH unwrap helper",
            file_function="metric-periphery/contracts/base/PeripheryPayments.sol::unwrapWETH9",
            entrypoint="metric-periphery/contracts/base/PeripheryPayments.sol::unwrapWETH9",
            call_path="unwrapWETH9 -> check router WETH balance -> withdraw WETH -> native ETH transfer to recipient",
            values="router-held WETH, native ETH sent, and whether leftover balances from earlier public steps are isolated to the right user",
            control_hint="This helper is public and balance-based, so any earlier step that strands WETH on the router can turn into a direct theft path if attribution is weak.",
            validation_focus="Leave controlled WETH residue on the router across different public call sequences and assert only the rightful caller can unwrap or claim it.",
        ),
        Target(
            short="token sweep and ETH refund",
            file_function="metric-periphery/contracts/base/PeripheryPayments.sol::{sweepToken,refundETH}",
            entrypoint="metric-periphery/contracts/base/PeripheryPayments.sol::{sweepToken,refundETH}",
            call_path="public helper -> inspect router-held token or ETH balance -> transfer full balance to caller-chosen recipient",
            values="all router-held residue, including dust left by prior swaps, permit flows, or partial WETH conversions",
            control_hint="These are public helpers, so any accounting bug that leaves third-party residue on the router converts directly into user-stealable value.",
            validation_focus="Intentionally strand balances through revert-prone public paths and verify no unrelated caller can sweep or refund value created by someone else's transaction steps.",
        ),
        Target(
            short="permit helpers",
            file_function="metric-periphery/contracts/base/SelfPermit.sol::{selfPermit,selfPermitIfNecessary,selfPermitAllowed,selfPermitAllowedIfNecessary}",
            entrypoint="metric-periphery/contracts/base/SelfPermit.sol::*",
            call_path="public permit helper -> token permit -> allowance consumed by later router payment flow",
            values="router allowance, payer identity, and whether permit execution order can make the router spend beyond what the user intended in the same transaction",
            control_hint="The caller supplies both permit material and call ordering, so any stale-allowance or wrong-owner assumption is a public exploit surface.",
            validation_focus="Compose permit plus swap plus sweep multicalls and assert the allowance consumed is exactly the one the current caller intended to grant in that transaction.",
        ),
        Target(
            short="exact-share liquidity adder",
            file_function="metric-periphery/contracts/MetricOmmPoolLiquidityAdder.sol::addLiquidityExactShares",
            entrypoint="metric-periphery/contracts/MetricOmmPoolLiquidityAdder.sol::addLiquidityExactShares",
            call_path="addLiquidityExactShares -> set pay context -> pool.addLiquidity -> metricOmmModifyLiquidityCallback -> clear pay context",
            values="payer identity, max token caps, callback caller binding, and ownership of the minted position",
            control_hint="The user controls payer, owner, salt, and share vector, so callback settlement and position attribution must stay aligned under every valid public combination.",
            validation_focus="Assert exact-share adds cannot route callback pulls to the wrong pool or mint value into a different owner/salt key than the caller expected.",
        ),
        Target(
            short="weighted liquidity adder",
            file_function="metric-periphery/contracts/MetricOmmPoolLiquidityAdder.sol::addLiquidityWeighted",
            entrypoint="metric-periphery/contracts/MetricOmmPoolLiquidityAdder.sol::addLiquidityWeighted",
            call_path="weighted add -> probe addLiquidity revert -> scale weights to shares -> paying addLiquidity",
            values="the probed token needs, the scaled share vector, cursor bounds, and whether the paid second call still matches the probe assumptions",
            control_hint="This public flow intentionally spans two liquidity calculations separated by a user-visible state window, so races and stale assumptions matter.",
            validation_focus="Move the pool between probe and pay phases and assert the cursor bounds, scaled shares, and max token caps either still hold or cause a safe revert.",
        ),
        Target(
            short="live quoter callback path",
            file_function="metric-periphery/contracts/lens/MetricOmmSwapQuoter.sol::quoteLiveExactIn",
            entrypoint="metric-periphery/contracts/lens/MetricOmmSwapQuoter.sol::quoteLiveExactIn",
            call_path="quoteLiveExactIn -> pool.swap simulation via callback reverts -> decode swap deltas -> quote consumer uses result",
            values="quoted input/output, path decoding, callback caller binding, and any integrator decision based on the quote",
            control_hint="Although this is a quote surface, the user can exploit it if the quoted result predictably induces a live loss-making execution against the same pool state.",
            validation_focus="Compare live quote results with the next real swap under the same state and flag any deterministic divergence large enough to exceed Sherlock thresholds.",
        ),
    ),
    vectors=(
        Vector(
            title="stale callback context",
            question_focus="transient callback authority survives longer than the exact public swap step that created it",
            exploit="Trigger a revert or nested router path and then try to make a later public step inherit the stale pool/token/payer context.",
            invariant="Router callback state must be unique to one live swap step and must be cleared on every success and failure path.",
            impact="Critical direct loss if stale callback authority can charge or redirect another user's funds.",
        ),
        Vector(
            title="path-direction mismatch",
            question_focus="the public path, bitmap, and hop token assumptions stop matching the pool actually called",
            exploit="Use a valid-looking path whose repeated token or repeated pool shape stresses the hop-direction derivation and payer updates.",
            invariant="Each hop must consume the exact token and direction implied by the user-supplied path and bitmap.",
            impact="High direct user loss through settlement against the wrong pool or wrong token leg.",
        ),
        Vector(
            title="exact-output overpayment",
            question_focus="recursive exact-output accounting grants the output but charges more input than the user-approved maximum should allow",
            exploit="Force a recursion edge where one hop records the output correctly but another hop overstates the required prior-hop input.",
            invariant="Exact-output recursion must never charge more than the sum implied by the realized hop outputs and the user's max input.",
            impact="Critical direct loss from overpaying input on a publicly callable router path.",
        ),
        Vector(
            title="residue theft",
            question_focus="router-held ETH or ERC20 residue from one public step becomes claimable by a later caller through a helper",
            exploit="Strand value on the router through a legitimate path, then claim it through an unwrap, sweep, or refund helper.",
            invariant="No public helper may transfer value that is economically attributable to a different user's earlier router step.",
            impact="High direct loss of user-approved token or ETH value.",
        ),
        Vector(
            title="permit-order confusion",
            question_focus="permit execution order lets the router spend a different allowance than the caller intended for the current swap",
            exploit="Mix permit helpers with multicall and swap steps so allowance state differs from what the final payment path assumes.",
            invariant="The router must only spend the allowance the current caller intentionally granted for the current transaction path.",
            impact="High direct loss if a caller can be induced to spend more than the swap they authorized.",
        ),
        Vector(
            title="WETH-native double counting",
            question_focus="public payment helpers treat existing native ETH and WETH balances as if they belong to the same user step",
            exploit="Use `msg.value` plus router-held native or WETH residue to see whether a later path receives value twice or from the wrong payer.",
            invariant="Native ETH, WETH deposits, and ERC20 pull settlement must remain attributable to one exact public payment obligation.",
            impact="High direct loss or stranded value above contest thresholds.",
        ),
        Vector(
            title="probe-pay race",
            question_focus="the liquidity-adder probe phase measures one state but the paid phase executes against another reachable state",
            exploit="Move the pool publicly between probe and payment so the scaled shares no longer correspond to the probed token requirements.",
            invariant="Weighted liquidity add must either revalidate the probed assumptions or revert; it must never silently mint under a stale quote.",
            impact="Medium/High LP-principal loss or broken liquidity add functionality.",
        ),
        Vector(
            title="owner-salt misattribution",
            question_focus="the public liquidity-adder flow mints or burns value into a different owner/salt identity than the payer intended",
            exploit="Stress owner/payer separation and multicall ordering until callback payment and position ownership stop matching.",
            invariant="Every paid liquidity action must mint value only into the exact owner/salt position encoded in the public request.",
            impact="High direct loss if user-paid tokens can be minted into another position key.",
        ),
        Vector(
            title="quote-execution divergence",
            question_focus="a public quote surface returns a result that predictably causes a loss-making live execution under nearly the same state",
            exploit="Obtain a live quote, shift the state through a tiny public action, and execute before the consumer notices the divergence.",
            invariant="A quote helper intended for live routing must not diverge from the live path in a way that predictably exceeds the contest loss thresholds.",
            impact="Medium deterministic loss-making execution by integrators or users who trust the quote path.",
        ),
        Vector(
            title="extension-data propagation bug",
            question_focus="per-hop or per-liquidity extension payloads are delivered to a different step than the caller intended",
            exploit="Mix different extension payloads across hops or liquidity calls and see whether the router/adder forwards them to the wrong protection boundary.",
            invariant="Each public step must deliver the exact extension payload intended for that step and no other.",
            impact="High if a guard or accounting extension can be bypassed through wrong payload routing.",
        ),
    ),
)


DOMAIN_4 = Domain(
    name="extensions-guards-allowlists",
    controls=(
        "public `swap` calls through the pool or router with crafted `extensionData`",
        "public `addLiquidity` or `addLiquidityWeighted` calls with owner/payer separation",
        "remove-liquidity calls while the pool is paused and extensions still observe state",
        "two-transaction public sequences that move the pool just before the guarded call",
        "multi-hop router execution where only some hops carry extension payloads",
        "bin-local liquidity positions that sit exactly at a guard threshold",
        "permissionless pool creation that wires a legitimate extension set at deployment",
        "alternating swap directions across consecutive blocks to stress rolling observations",
    ),
    states=(
        "the extension set is active on a production-style pool with non-zero fees",
        "the guarded operation touches only the active bin and one adjacent bin",
        "the guard threshold is hit exactly after a small state-moving precursor action",
        "the pool is paused for swaps but LP withdrawals remain live",
        "the router forwards different extension payloads across otherwise connected hops",
    ),
    targets=(
        Target(
            short="before-swap hook ordering",
            file_function="metric-core/contracts/ExtensionCalling.sol::_beforeSwap",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap -> ExtensionCalling._beforeSwap -> configured extension order -> SwapMath/pool execution",
            values="hook order, sender/recipient binding, bid/ask snapshot, price limit, and the exact extension payload consumed before settlement",
            control_hint="Every real guard on the swap path depends on this dispatcher preserving the right order and arguments for public user calls.",
            validation_focus="Deploy pools with multiple live extensions and assert each before-swap hook receives the same sender, limit, bid/ask, and payload the pool used for settlement.",
        ),
        Target(
            short="after-swap hook ordering",
            file_function="metric-core/contracts/ExtensionCalling.sol::_afterSwap",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap -> settle deltas -> ExtensionCalling._afterSwap -> post-state guard checks",
            values="packed slot0 before/after snapshots, swap deltas, protocol-fee amount, and the extension's view of the final state",
            control_hint="Post-trade protections like stop-loss rely on this hook seeing the same final state the pool already committed.",
            validation_focus="Assert every after-swap hook sees the exact final slot0 and delta values committed by the pool and cannot be skipped or misordered for public swaps.",
        ),
        Target(
            short="before-add-liquidity hook ordering",
            file_function="metric-core/contracts/ExtensionCalling.sol::_beforeAddLiquidity",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::addLiquidity",
            call_path="addLiquidity -> ExtensionCalling._beforeAddLiquidity -> LiquidityLib.addLiquidity",
            values="the owner, salt, share vector, and extension payload that a deposit guard or accounting extension sees before minting",
            control_hint="Any deposit-side guard is only as strong as the argument binding and hook ordering on this public add-liquidity path.",
            validation_focus="Assert add-liquidity hooks receive the same owner/salt/share vector that the pool later uses to mint shares and charge callback payment.",
        ),
        Target(
            short="deposit allowlist gate",
            file_function="metric-periphery/contracts/extensions/DepositAllowlistExtension.sol::beforeAddLiquidity",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::addLiquidity and metric-periphery/contracts/MetricOmmPoolLiquidityAdder.sol::addLiquidity*",
            call_path="public liquidity flow -> beforeAddLiquidity hook -> allowAll/allowedDepositor lookup keyed by pool and owner",
            values="the identity actually checked against the allowlist and whether a disallowed depositor can still mint LP shares",
            control_hint="The attacker can separate payer from owner and can route through the liquidity adder, so the checked identity has to be exactly the one the pool intends to gate.",
            validation_focus="Exercise direct pool adds and liquidity-adder adds with mismatched owner/payer pairs and assert the allowlist always gates the economically relevant depositor.",
        ),
        Target(
            short="swap allowlist gate",
            file_function="metric-periphery/contracts/extensions/SwapAllowlistExtension.sol::beforeSwap",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap and metric-periphery/contracts/MetricOmmSimpleRouter.sol::exact*",
            call_path="public swap -> beforeSwap hook -> allowAll/allowedSwapper lookup keyed by pool and sender",
            values="the exact swapper identity checked by the hook and whether router-mediated swaps preserve that identity",
            control_hint="Because public users may enter through the router, the hook must gate the same actor the pool designers thought they were allowlisting.",
            validation_focus="Test direct swaps and router swaps on allowlisted pools and assert the hook cannot be bypassed by routing through an intermediate public contract.",
        ),
        Target(
            short="oracle stop-loss state transition",
            file_function="metric-periphery/contracts/extensions/OracleValueStopLossExtension.sol::afterSwap and _afterSwapOracleStopLoss",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap -> afterSwap hook -> PoolStateLibrary reads -> metrics -> watermark update or revert",
            values="current bin metrics, decayed watermarks, drawdown floor, and the decision to block one or both swap directions",
            control_hint="A public trader can choose the exact moment and direction that touches the watermarks, so the guard must fail closed on boundary conditions.",
            validation_focus="Drive swaps that move the metric exactly to, above, and below the floor and assert the stop-loss always blocks the bad direction before user funds leak.",
        ),
        Target(
            short="oracle stop-loss high-watermark math",
            file_function="metric-periphery/contracts/extensions/OracleValueStopLossExtension.sol::{_metrics,_decayed,_applyWatermark}",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="public swap -> afterSwap -> per-bin metric computation against decayed watermarks",
            values="per-share token0/token1 metrics, decay clocks, and the one-directional loss floor that should stop further value leakage",
            control_hint="The attacker cannot change admin settings, but can time public swaps against bins whose metrics sit exactly on the decay boundary.",
            validation_focus="Model decayed watermark progression over time and assert the public swap path never permits a trade that should have triggered the configured floor.",
        ),
        Target(
            short="price velocity guard",
            file_function="metric-periphery/contracts/extensions/PriceVelocityGuardExtension.sol::beforeSwap",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="swap -> beforeSwap hook -> mid-price derivation -> squared change check against last tracked mid price",
            values="`lastMidPriceX64`, `lastUpdateBlock`, `maxChangePerBlockE18`, and the mid-price the next public swap is allowed to use",
            control_hint="A public trader controls exact timing and direction, so any boundary bug in the per-block velocity formula is directly reachable.",
            validation_focus="Vary block gaps and mid-price jumps across public swaps and assert no user can exceed the configured velocity envelope without reverting.",
        ),
        Target(
            short="base extension pool identity",
            file_function="metric-periphery/contracts/extensions/base/BaseMetricExtension.sol::{onlyPool,onlyFactory}",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::{swap,addLiquidity,removeLiquidity}",
            call_path="public pool action -> extension callback entry -> BaseMetricExtension pool/factory identity checks",
            values="which pool is authorized to call each extension and whether one pool can cause another pool's extension state to be consulted",
            control_hint="Extensions are shared across pools, so the public swap or liquidity action must not let one pool bleed configuration into another.",
            validation_focus="Deploy multiple pools using the same extension instance and assert no public action on one pool can pass onlyPool checks while consuming another pool's config.",
        ),
        Target(
            short="router and adder extension-data forwarding",
            file_function="metric-periphery/contracts/MetricOmmSimpleRouter.sol and metric-periphery/contracts/MetricOmmPoolLiquidityAdder.sol extensionData forwarding",
            entrypoint="metric-periphery/contracts/MetricOmmSimpleRouter.sol::exact* and metric-periphery/contracts/MetricOmmPoolLiquidityAdder.sol::addLiquidity*",
            call_path="public router or adder call -> forward extensionData to pool -> ExtensionCalling dispatches to live extensions",
            values="which extension payload each hop or liquidity operation consumes and whether a required guard sees the intended bytes",
            control_hint="The attacker controls extension payload distribution across public periphery steps, so forwarding mistakes turn into real bypasses.",
            validation_focus="Send distinct payloads per hop or per liquidity call and assert the correct extension receives exactly the intended bytes on-chain.",
        ),
    ),
    vectors=(
        Vector(
            title="hook skip or reorder",
            question_focus="a configured extension hook is reachable but executes in the wrong order or not at all",
            exploit="Use a public action that traverses multiple extensions and look for an ordering gap that changes the effective protection boundary.",
            invariant="Configured hooks must execute exactly once and in the validated order on every live user flow.",
            impact="High direct loss if a protection hook silently fails open.",
        ),
        Vector(
            title="wrong-actor binding",
            question_focus="the hook checks the wrong actor among sender, owner, payer, or recipient",
            exploit="Separate payer from owner or route through the router so the extension sees a different actor than the protocol intended to gate.",
            invariant="Every guard must key authorization to the same actor that the economic action is actually attributed to.",
            impact="High direct loss or policy bypass on curated pools.",
        ),
        Vector(
            title="payload mismatch",
            question_focus="extension payload bytes are valid but delivered to the wrong hop or wrong liquidity operation",
            exploit="Use distinct public payloads across steps and see whether a guard consumes bytes intended for a different step.",
            invariant="Each extension invocation must consume only the bytes intended for that exact public action.",
            impact="High if a required guard can be bypassed through wrong payload routing.",
        ),
        Vector(
            title="allowlist bypass",
            question_focus="a curated pool's allowlist can be bypassed through a public router or liquidity-adder path",
            exploit="Enter through the supported periphery path rather than the direct pool call and see whether the identity check changes.",
            invariant="A curated pool must enforce the same allowlist policy regardless of which supported public entrypoint reaches it.",
            impact="High direct loss or curation failure if disallowed users can still trade or deposit.",
        ),
        Vector(
            title="watermark boundary bug",
            question_focus="the stop-loss threshold is hit but the public swap still executes because the boundary math fails open",
            exploit="Move the pool metric exactly onto a drawdown or decay boundary and then attempt the loss-making direction.",
            invariant="Stop-loss protection must fail closed at every watermark boundary that should block further value leakage.",
            impact="High bad-price or value-leak execution that the configured protection was supposed to stop.",
        ),
        Vector(
            title="velocity-envelope bypass",
            question_focus="the per-block price-change cap is computed from stale or mis-squared values",
            exploit="Use public timing across consecutive blocks so the actual mid-price jump exceeds the intended envelope without reverting.",
            invariant="Allowed price movement per block must remain within the exact configured squared-envelope check.",
            impact="High if manipulated or stale prices can still reach live swaps.",
        ),
        Vector(
            title="cross-pool config bleed",
            question_focus="shared extension instances let one pool's configuration affect another pool's public flow",
            exploit="Use public actions on one pool after another pool has updated shared extension storage or observations.",
            invariant="Extension state must be namespaced by pool strongly enough that one pool cannot authorize or disable another pool's protections.",
            impact="High if a public user can exploit one pool's config to break another pool's safety boundary.",
        ),
        Vector(
            title="before-after inconsistency",
            question_focus="the before-hook and after-hook observe materially different transaction context than the pool actually settled",
            exploit="Force a boundary case where post-state checks rely on an initial snapshot or direction flag that no longer matches the realized execution.",
            invariant="Before/after hooks must agree with the same settled trade or liquidity action the pool committed on-chain.",
            impact="Medium/High if post-state protections can be bypassed on real user flows.",
        ),
        Vector(
            title="paused-flow regression",
            question_focus="a paused pool still exposes a public flow that an extension handles using active-swap assumptions",
            exploit="Withdraw or otherwise interact during pause and look for an extension branch that assumes swaps are still active.",
            invariant="Pause semantics must remain coherent across core logic and every active extension callback.",
            impact="Medium broken core functionality or constrained loss of LP funds.",
        ),
        Vector(
            title="timed-threshold manipulation",
            question_focus="a small public precursor action can place the next guarded trade just on the permissive side of a threshold that should have blocked it",
            exploit="Use two public transactions in sequence so the second one benefits from stale threshold state or observation updates.",
            invariant="Guard thresholds must update atomically enough that one public action cannot invalidate the safety assumptions of the next.",
            impact="High if timing lets an attacker bypass a live loss-prevention control.",
        ),
    ),
)


DOMAIN_5 = Domain(
    name="price-providers-and-factories",
    controls=(
        "public swaps that force the pool to read its price provider at a boundary quote",
        "swap direction and `priceLimitX64` choices around the current oracle mid",
        "synthetic two-feed provider configurations created through the scoped factory path",
        "provider registration parameters passed through the public oracle registration path",
        "live source-mode operation where the source quote sits near the anchor-band edge",
        "mixed-decimal token pairs whose provider converts between 8-decimal oracle values and Q64.64 prices",
        "mutable-provider pools that later rely on the same provider assumptions during live swaps",
        "quote and lens reads taken immediately before the user executes the live swap",
    ),
    states=(
        "the provider is in reference mode with no custom source",
        "the provider is in source mode and the source sits near the allowed clamp edge",
        "the provider uses a synthetic ratio between two oracle feeds",
        "the pool uses a 6/18 token pair and non-zero min-margin or confidence settings",
        "the oracle mid is valid but its spread or staleness sits close to the rejection boundary",
    ),
    targets=(
        Target(
            short="anchored provider band clamp",
            file_function="smart-contracts-poc/contracts/AnchoredPriceProvider.sol::getBidAndAskPrice and _computeBidAsk",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="pool.swap -> provider.getBidAndAskPrice -> oracle.price(feedId, pool) -> band clamp -> pool swap math",
            values="`bid`, `ask`, anchor `mid`, spread, `minMargin`, and the final clamped quote consumed by the pool",
            control_hint="A public trader cannot change trusted roles, but can absolutely choose the swap timing and direction when the live quote is sitting on the clamp boundary.",
            validation_focus="Drive swaps when the anchor quote is near every band edge and assert the pool never receives a quote tighter than the intended reference envelope.",
        ),
        Target(
            short="anchored provider synthetic ratio",
            file_function="smart-contracts-poc/contracts/AnchoredPriceProvider.sol::_readLeg and ratio-mode quote path",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="pool.swap -> AnchoredPriceProvider two-feed read -> ratio computation -> band clamp -> swap math",
            values="base-feed mid, quote-feed mid, combined spread, and the final ratio quote the pool treats as canonical",
            control_hint="Synthetic ratio mode is valid production behavior, so any direction, division, or spread-composition bug here is squarely in scope.",
            validation_focus="Compare single-feed and two-feed provider variants under the same public swap assumptions and assert the ratio path preserves pair direction and bounded spread.",
        ),
        Target(
            short="protected provider read path",
            file_function="smart-contracts-poc/contracts/ProtectedPriceProvider.sol::getBidAndAskPrice and _computeBidAsk",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="pool.swap -> ProtectedPriceProvider.getBidAndAskPrice -> oracle.price(feedId, pool) -> price guard and confidence shaping",
            values="`MAX_TIME_DELTA`, price-guard bounds, confidence-shaped bid/ask, and the final quote used for settlement",
            control_hint="This is the canonical non-anchored provider path for live swaps, so public timing against stale or wide-spread edges matters.",
            validation_focus="Stress swaps around time, spread, and price-guard boundaries and assert every rejected quote fails closed before the pool can settle a trade.",
        ),
        Target(
            short="protected L2 provider read path",
            file_function="smart-contracts-poc/contracts/ProtectedPriceProviderL2.sol::getBidAndAskPrice and sequencer/staleness checks",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="pool.swap -> ProtectedPriceProviderL2 -> oracle read -> L2-specific freshness and sequencer checks -> quote shaping",
            values="sequencer freshness, time-delta checks, confidence shaping, and the final bid/ask the pool consumes",
            control_hint="The user only needs a public swap and chain conditions near a boundary if the L2 freshness logic fails open.",
            validation_focus="Simulate sequencer or timing edge conditions in tests and assert no public swap can proceed on quotes the L2 provider should have rejected.",
        ),
        Target(
            short="provider token binding at creation",
            file_function="metric-core/contracts/MetricOmmPoolFactory.sol::createPool provider/token validation path",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool",
            call_path="createPool -> validate token/provider pair -> deploy pool -> later pool.swap consumes provider quote",
            values="provider token0/token1, pool token0/token1, and whether the deployed pool later reads the right pair direction",
            control_hint="A public pool creator chooses both tokens and provider, so pair-direction mismatches are only prevented by scoped validation.",
            validation_focus="Create pools with providers that are almost but not exactly the same pair and assert the factory rejects every mismatch before deployment.",
        ),
        Target(
            short="permissionless oracle registration",
            file_function="smart-contracts-poc/contracts/oracles/providers/OracleBase.sol::register",
            entrypoint="smart-contracts-poc/contracts/oracles/providers/OracleBase.sol::register",
            call_path="public register -> approved factory check -> isPool(pool) check -> registeredPool mapping update -> later provider price read",
            values="the `(feedId, pool)` registration binding, blacklist-clearing side effects, and whether later reads attribute to the intended pool",
            control_hint="Registration is intentionally permissionless, so the binding and blacklist semantics have to stay exact even under adversarial public usage.",
            validation_focus="Attempt conflicting public registrations and assert only the intended `(feedId, pool)` pair becomes active and no unrelated pool read is re-enabled.",
        ),
        Target(
            short="provider factory ownership and updater assumptions",
            file_function="smart-contracts-poc/contracts/PriceProviderFactory.sol and smart-contracts-poc/contracts/AnchoredProviderFactory.sol provider ownership model",
            entrypoint="metric-core/contracts/MetricOmmPoolFactory.sol::createPool and smart-contracts-poc/contracts/oracles/providers/OracleBase.sol::register",
            call_path="factory-created provider -> later public swap or registration relies on provider ownership and approved-factory assumptions",
            values="provider creator identity, approved factory assumptions, and whether live users can rely on the provider shape they were routed into",
            control_hint="Trusted roles remain trusted, but any bug that lets a permissionless caller bind the wrong provider assumptions into a live pool is in scope.",
            validation_focus="Create pools around provider ownership and approved-factory boundaries and assert later public swaps always read the intended provider semantics.",
        ),
        Target(
            short="confidence and margin shaping",
            file_function="smart-contracts-poc/contracts/AnchoredPriceProvider.sol and ProtectedPriceProvider.sol confidence or margin-step shaping",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="public swap -> provider read -> confidence adjustment and margin-step transform -> final bid/ask check",
            values="`confidenceParam`, `marginStep`, the shaped pre-clamp quote, and the final bid/ask the pool treats as executable",
            control_hint="The user only needs a public swap when the shaped quote is near zero, inverted, or right on the clamp boundary.",
            validation_focus="Force confidence and margin-step shaping to every edge case and assert the final bid/ask still respects the documented one-directional safety guarantee.",
        ),
        Target(
            short="provider-backed state views",
            file_function="metric-periphery/contracts/lens/MetricOmmPoolDataProvider.sol::distanceFromProvidedPriceX64 and metric-periphery/contracts/lens/MetricOmmSwapQuoter.sol",
            entrypoint="metric-periphery/contracts/lens/MetricOmmPoolDataProvider.sol::distanceFromProvidedPriceX64 and metric-periphery/contracts/lens/MetricOmmSwapQuoter.sol::quoteLiveExactIn",
            call_path="public lens or quote -> provider-backed state read -> integrator or user executes live swap",
            values="distance from provided price, quoted output, and any live execution that consumes those provider-derived values",
            control_hint="Medium-severity provider bugs often show up here first because a public consumer trusts a view that diverges from the live swap path.",
            validation_focus="Compare provider-backed view outputs with the next live swap and flag any deterministic divergence that creates a reproducible loss-making execution.",
        ),
        Target(
            short="provider staleness and spread rejection",
            file_function="smart-contracts-poc/contracts/AnchoredPriceProvider.sol and smart-contracts-poc/contracts/ProtectedPriceProvider.sol rejection boundaries",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="public swap -> provider read -> stale/spread/guard checks -> feed-stalled or live quote",
            values="reference staleness, max-spread, price-guard checks, and whether the pool gets a rejected or accepted quote",
            control_hint="A public attacker cannot corrupt the oracle, but can absolutely attempt trades when the quote is just about to become invalid.",
            validation_focus="Move oracle timestamps and spreads across their exact boundaries and assert every reachable quote transition is monotonic and fails closed.",
        ),
    ),
    vectors=(
        Vector(
            title="band-escape clamp bug",
            question_focus="the final quote becomes tighter than the documented anchor band under a reachable edge case",
            exploit="Reach a source or confidence boundary where the pre-clamp quote and final clamp stop enforcing the one-directional safety guarantee.",
            invariant="The final provider quote must never be tighter than the allowed band around the trusted anchor.",
            impact="Critical bad-price execution that lets public traders extract value beyond the permitted uncertainty envelope.",
        ),
        Vector(
            title="synthetic ratio direction error",
            question_focus="two-feed ratio mode uses the right feeds but the wrong direction, spread composition, or rounding convention",
            exploit="Trigger a public swap through a synthetically priced pool and see whether the ratio quote moves opposite to the intended pair orientation.",
            invariant="Synthetic provider mode must preserve pair direction and bounded spread exactly as documented.",
            impact="Critical direct loss if pools trade against an inverted or materially wrong synthetic quote.",
        ),
        Vector(
            title="staleness fail-open",
            question_focus="a quote that should be stale or sequencer-invalid is still admitted to a live swap",
            exploit="Trade exactly at the freshness boundary and see whether the provider returns a valid-looking quote instead of failing closed.",
            invariant="No stale, future, or sequencer-invalid quote may reach pool swap math.",
            impact="High bad-price execution on production swaps.",
        ),
        Vector(
            title="spread sentinel misuse",
            question_focus="a sentinel, zero, or max-spread value is decoded as a usable quote instead of a halt condition",
            exploit="Wait for a reachable spread boundary and see whether the provider produces bid/ask values that should have been rejected.",
            invariant="Sentinel or excessive spread states must halt quoting before the pool receives an executable bid/ask pair.",
            impact="High if a broken oracle state still drives real swaps.",
        ),
        Vector(
            title="pair-binding mismatch",
            question_focus="the provider and pool token pair look compatible at deployment but diverge at runtime",
            exploit="Deploy a permissionless pool whose provider passes superficial validation while the live swap path consumes the wrong pair semantics.",
            invariant="The provider pair consumed during live swaps must be exactly the pool pair the factory accepted.",
            impact="Critical direct loss through wrong-pair pricing.",
        ),
        Vector(
            title="Q64 or decimals mismatch",
            question_focus="oracle 8-decimal values and Q64.64 pool prices stop agreeing under a reachable rounding or decimal edge case",
            exploit="Use standard tokens and public trade sizes that push the provider conversion right onto a truncation boundary.",
            invariant="Provider conversions between oracle decimals and Q64.64 must preserve order, monotonicity, and safe rounding.",
            impact="Medium/High loss-making swaps or LP value leakage above contest thresholds.",
        ),
        Vector(
            title="registration-side effect bug",
            question_focus="permissionless registration re-enables or binds more than the intended `(feedId, pool)` relation",
            exploit="Use public registration calls to clear blacklist or activate a pool association that later price reads trust too broadly.",
            invariant="Permissionless registration must only authorize the exact pool-feed relation paid for by the caller.",
            impact="High if unauthorized pools or stale blacklist states can influence production reads.",
        ),
        Vector(
            title="confidence-shaping inversion",
            question_focus="confidence or margin shaping yields zero, inverted, or otherwise malformed quotes that still appear executable",
            exploit="Trade when shaping pushes bid and ask right onto the inversion boundary and see whether the provider still returns them as live.",
            invariant="Bid must stay positive and strictly below ask after every shaping and clamp step.",
            impact="High direct loss from malformed but accepted quotes reaching swaps.",
        ),
        Vector(
            title="provider-backed view divergence",
            question_focus="provider-backed lens or quoter output diverges deterministically from the live provider path used by the swap",
            exploit="Consume a public quote or distance metric and execute before the state materially changes, looking for a repeatable mismatch.",
            invariant="Provider-backed user or integrator views must not diverge from the live swap semantics enough to cause deterministic losses.",
            impact="Medium predictable loss-making execution from trusted views or quotes.",
        ),
        Vector(
            title="rejection-boundary discontinuity",
            question_focus="crossing a documented spread, staleness, or guard threshold yields a discontinuity the live swap path handles incorrectly",
            exploit="Trade exactly at the transition where the provider should switch from live quote to halt condition.",
            invariant="Every rejection boundary must transition cleanly and fail closed under public access.",
            impact="High bad-price execution or broken swap functionality at quote boundaries.",
        ),
    ),
)


DOMAIN_6 = Domain(
    name="oracles-updates-abuse-protection",
    controls=(
        "permissionless compressed-oracle pusher delegation and revocation calls",
        "permissionless compressed-oracle signed slot updates",
        "permissionless compressed-oracle batch fallback pushes",
        "permissionless Chainlink Data Streams report submission",
        "permissionless Pyth Lazer fallback payload submission",
        "public oracle registration that later enables pool reads",
        "public swaps that trigger the provider's attributed oracle read path",
        "batched or repeated updates where newer and older reports race in the same block",
    ),
    states=(
        "the target feed has a prior valid value and a new update sits on the timestamp boundary",
        "the target feed has never been pushed before and its zero-value sentinel behavior matters",
        "the feed uses a packed spread or codebook boundary value near the sentinel representation",
        "a registration or blacklist side effect happened shortly before the next live provider read",
        "multiple reports for the same feed arrive in different orders within one transaction or block",
    ),
    targets=(
        Target(
            short="compressed pusher delegation",
            file_function="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::allowPushers",
            entrypoint="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::allowPushers",
            call_path="public allowPushers -> EIP-191 signature recovery -> namespaceRemapping update -> later fallback pushes use delegated namespace",
            values="the delegated namespace owner, replay scope, and every future slot write attributed to the delegated pusher",
            control_hint="Delegation is intentionally permissionless, so signature domain separation and replay resistance are the only things preventing namespace hijack.",
            validation_focus="Replay and cross-context-test pusher signatures across creators, deadlines, chain ids, and contract addresses and assert no delegated namespace can be claimed twice.",
        ),
        Target(
            short="compressed contract-pusher delegation",
            file_function="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::allowContractPushers",
            entrypoint="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::allowContractPushers",
            call_path="public allowContractPushers -> staticcall isPusher(creator) -> namespaceRemapping update",
            values="who is treated as an authorized contract pusher and which namespace their later fallback writes can mutate",
            control_hint="This path trusts a live contract response instead of a signature, so any ambiguity in that trust boundary is publicly reachable.",
            validation_focus="Use varied contract-pusher behaviors and assert delegation only succeeds for the exact creator/contract relation the oracle intended to trust.",
        ),
        Target(
            short="compressed self-revocation and removal",
            file_function="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::{revokePusher,removePushers}",
            entrypoint="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::{revokePusher,removePushers}",
            call_path="public revoke/remove -> namespaceRemapping clear -> later fallback pushes revert to creator or self namespace",
            values="the namespace actually revoked, any surviving stale delegation, and whether later pushes still land in the old namespace",
            control_hint="Delegation clean-up is a public surface because any stale remapping after revoke is effectively latent write authority.",
            validation_focus="Exercise revoke/remove interleavings and assert no later public push can still write into a namespace that should have been detached.",
        ),
        Target(
            short="compressed signed update path",
            file_function="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::updateBySignature",
            entrypoint="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::updateBySignature",
            call_path="public updateBySignature -> timestamp freshness check -> EIP-191 signature recovery -> packed slot write",
            values="feed creator, slot id, timestamp monotonicity, and the packed slot contents later decoded by live readers",
            control_hint="The entire signed update path is permissionless by design, so signature domain separation and monotonicity are the real safety boundary.",
            validation_focus="Cross-test signatures against different chain ids, contract addresses, slot ids, and timestamps and assert no wrong-namespace update is accepted.",
        ),
        Target(
            short="compressed fallback push path",
            file_function="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::fallback",
            entrypoint="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::fallback",
            call_path="public fallback push -> namespace resolution -> per-word timestamp check -> packed slot overwrite if newer",
            values="namespace selection, slot ids, timestamp ordering, and the packed feed data later returned by `price` and `getOracleData`",
            control_hint="Any externally owned account can push into its own namespace without setup, so slot packing and timestamp monotonicity must be airtight.",
            validation_focus="Push boundary-case packed words through fallback and assert every accepted overwrite decodes exactly as later price readers expect.",
        ),
        Target(
            short="Chainlink report ingestion",
            file_function="smart-contracts-poc/contracts/oracles/providers/ChainlinkOracle.sol::{updateReport,updateReports}",
            entrypoint="smart-contracts-poc/contracts/oracles/providers/ChainlinkOracle.sol::{updateReport,updateReports}",
            call_path="public report submission -> verifierProxy.verify -> report decode -> timestamp/freshness gate -> oracleData write",
            values="feed id, normalized mid price, spread, timestamp, and ordering across single and batched report submissions",
            control_hint="Submission is permissionless because DON verification is the trust anchor, so decode, version dispatch, and timestamp ordering have to stay exact.",
            validation_focus="Submit mixed schema reports, repeated feed updates, and batch orders and assert the stored feed state is monotonic and correctly normalized every time.",
        ),
        Target(
            short="Pyth fallback ingestion",
            file_function="smart-contracts-poc/contracts/oracles/providers/PythOracle.sol::fallback",
            entrypoint="smart-contracts-poc/contracts/oracles/providers/PythOracle.sol::fallback",
            call_path="public fallback payload -> feed id list decode -> LazerConsumer verification -> oracleData writes",
            values="decoded feed id list, payload offsets, verified feed contents, and the final oracleData entries later consumed by price providers",
            control_hint="The update path is public and payload-driven, so any calldata parsing ambiguity before signature verification is an exploitable surface.",
            validation_focus="Fuzz feed-list length and offset boundaries around valid signed payloads and assert the oracle stores only the verified feeds it intended to decode.",
        ),
        Target(
            short="providers-oracle registration gate",
            file_function="smart-contracts-poc/contracts/oracles/providers/OracleBase.sol::register",
            entrypoint="smart-contracts-poc/contracts/oracles/providers/OracleBase.sol::register",
            call_path="public register -> approved factory check -> isPool check -> blacklist clear -> registeredPool update -> later price(feedId,pool)",
            values="the exact pool/feed registration relation, blacklist state, and later attributed read authorization",
            control_hint="Registration is permissionless, so any overbroad side effect here becomes an unprivileged way to influence future production reads.",
            validation_focus="Register many pool/feed combinations and assert blacklist clearing and registeredPool writes never spill beyond the exact paid relation.",
        ),
        Target(
            short="providers-oracle attributed read path",
            file_function="smart-contracts-poc/contracts/oracles/providers/OracleBase.sol::price",
            entrypoint="metric-core/contracts/MetricOmmPool.sol::swap",
            call_path="pool.swap -> provider.getBidAndAskPrice -> oracle.price(feedId, pool) -> inSwap and registration checks",
            values="pool attribution, `inSwap()` binding, blacklist state, and the exact feed authorization checked before a live read",
            control_hint="The trader controls the public swap timing; if read attribution is fragile, a production pool can consume a quote it was not supposed to be authorized to read.",
            validation_focus="Stress `inSwap()` attribution and registration boundaries through real public swaps and assert the oracle never returns a live quote to the wrong pool/provider pair.",
        ),
        Target(
            short="compressed decode and codebook path",
            file_function="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::{getOracleData,_decodeCodebookIndex} and smart-contracts-poc/contracts/oracles/utils/{Codebook256,U64x32,TimeMs}.sol",
            entrypoint="smart-contracts-poc/contracts/oracles/compressed/CompressedOracle.sol::{price,getOracleData}",
            call_path="public read -> feedId decode -> slot layout load -> compressed field decode -> price providers later consume the result",
            values="decoded mid price, spread0/spread1, timestamp, and whether sentinel values are treated as valid or rejected",
            control_hint="This is the public read path that every later production quote depends on, so decoding mistakes are real loss surfaces if they ever slip through to live swaps.",
            validation_focus="Read feeds containing sentinel and boundary codebook values and assert every decoded price/spread state matches the documented fail-closed behavior.",
        ),
    ),
    vectors=(
        Vector(
            title="signature replay or domain-separation bug",
            question_focus="a valid signature for one context is also accepted in another context that changes who controls a namespace or feed update",
            exploit="Reuse a public signature across creators, deadlines, contracts, or chain ids until the oracle accepts it outside its intended scope.",
            invariant="Every signed oracle action must be bound to one exact creator, chain, contract, and action payload.",
            impact="Critical if a public attacker can hijack update authority over a production feed namespace.",
        ),
        Vector(
            title="monotonicity bypass",
            question_focus="an older or malformed timestamp still wins the race to become the live feed value",
            exploit="Submit updates in a public order that should have left the newer value canonical but instead lets a stale value survive or overwrite.",
            invariant="Live oracle state must be monotonically fresher under every permissionless update path.",
            impact="High bad-price execution if stale values can reach production swaps.",
        ),
        Vector(
            title="packed-slot decode confusion",
            question_focus="slot packing, sentinel markers, or codebook boundaries decode into a valid-looking price or spread that should have failed closed",
            exploit="Push or read a boundary compressed value whose spread or timestamp representation is easy to misinterpret.",
            invariant="Packed compressed data must decode unambiguously and reject every sentinel or malformed boundary state before price consumers trust it.",
            impact="Critical if a malformed compressed value can drive live pool pricing.",
        ),
        Vector(
            title="batch ordering anomaly",
            question_focus="batched update helpers produce a different final feed state than equivalent single updates",
            exploit="Submit the same logical update set in different public batch orders and look for a winner that should not have survived.",
            invariant="Single and batched update surfaces must converge to the same canonical latest feed state.",
            impact="Medium/High if batch ordering lets a user keep a worse oracle state live.",
        ),
        Vector(
            title="registration-side authorization bug",
            question_focus="public registration enables more read authority or clears more blacklist state than intended",
            exploit="Pay for one pool/feed registration and see whether a different pool or future read path also becomes authorized.",
            invariant="Registration and blacklist side effects must stay scoped to the exact pool/feed relation the caller paid for.",
            impact="High if unauthorized pools or providers can influence production price reads.",
        ),
        Vector(
            title="attribution bypass",
            question_focus="the attributed providers-oracle read path can be reached from a pool or provider context that should have been rejected",
            exploit="Trigger a public swap that arranges `inSwap()` and provider calls in a way the oracle misattributes.",
            invariant="Attributed oracle reads must be bound to the exact pool/provider pair that the live swap path intended to authorize.",
            impact="High if the wrong pool can consume a live quote from a feed it should not be allowed to read.",
        ),
        Vector(
            title="schema or resolution mix-up",
            question_focus="report version or timestamp-resolution dispatch decodes valid signed data under the wrong schema family",
            exploit="Submit a real report whose feed id sits near a schema or resolution boundary and see whether decode logic takes the wrong branch.",
            invariant="Every verified report must be decoded by exactly the schema and time-resolution family it was signed for.",
            impact="High bad-price execution if normalized oracle data is wrong despite successful verification.",
        ),
        Vector(
            title="delegation cleanup failure",
            question_focus="removing or revoking a pusher leaves stale write authority that can still affect future updates",
            exploit="Publicly revoke or remove delegation, then continue pushing data and see whether writes still land in the old namespace.",
            invariant="Delegation cleanup must fully remove the authority that later fallback or signed updates would otherwise reuse.",
            impact="High if stale update authority can continue writing production feed data.",
        ),
        Vector(
            title="zero-state fail-open",
            question_focus="an uninitialized or zero-value feed state later looks like a valid quote instead of a halt condition",
            exploit="Read or route through a feed that has never been safely initialized and look for a valid-looking price path anyway.",
            invariant="Never-pushed or zero-state feeds must fail closed before any provider or pool can consume them.",
            impact="High if uninitialized feeds can still drive live swap pricing.",
        ),
        Vector(
            title="utility rounding drift",
            question_focus="time, fixed-point, or codebook utility math shifts a live oracle value enough to exceed contest thresholds",
            exploit="Use boundary values whose decode is mathematically valid but rounded asymmetrically across update and read paths.",
            invariant="Utility math must preserve monotonicity and safe fail-closed behavior across every public oracle path.",
            impact="Medium/High if rounding drift reaches live swaps and causes measurable bad-price execution or fund loss.",
        ),
    ),
)


DOMAINS = (DOMAIN_1, DOMAIN_2, DOMAIN_3, DOMAIN_4, DOMAIN_5, DOMAIN_6)


def render_question(index: int, domain: Domain, target: Target, vector: Vector, state: str, control: str) -> str:
    title = f"{vector.title} in {target.short} when {state}"
    question = (
        f"Can an unprivileged attacker enter through `{target.entrypoint}` with {control} while {state}, "
        f"so that {vector.question_focus} along `{target.call_path}`, corrupting {target.values}? "
        f"{target.control_hint} {vector.exploit}"
    )
    return (
        f"Q{index}: {title}\n\n"
        f"Question\n"
        f"{question}\n\n"
        f"Target\n"
        f"- File/function: {target.file_function}\n"
        f"- Entrypoint: {target.entrypoint}\n"
        f"- Attacker controls: {control}\n"
        f"- Exploit idea: Reach `{target.call_path}` in a live public flow and show that {vector.exploit.lower()} The exact value at risk is {target.values}.\n"
        f"- Invariant to test: {vector.invariant} The concrete assertion should cover {target.values}.\n"
        f"- Expected Immunefi impact: {vector.impact}\n"
        f"- Fast validation: {target.validation_focus}\n"
    )


def generate_questions() -> list[str]:
    questions: list[str] = []
    for domain in DOMAINS:
        if len(domain.controls) != 8:
            raise ValueError(f"{domain.name} must define exactly 8 controls")
        if len(domain.states) != 5:
            raise ValueError(f"{domain.name} must define exactly 5 states")
        if len(domain.targets) != 10:
            raise ValueError(f"{domain.name} must define exactly 10 targets")
        if len(domain.vectors) != 10:
            raise ValueError(f"{domain.name} must define exactly 10 vectors")

        start_len = len(questions)
        for target in domain.targets:
            for vector in domain.vectors:
                for state in domain.states:
                    for control in domain.controls:
                        questions.append(
                            render_question(
                                len(questions) + 1,
                                domain,
                                target,
                                vector,
                                state,
                                control,
                            )
                        )
        added = len(questions) - start_len
        if added != TOTAL_PER_DOMAIN:
            raise AssertionError(f"{domain.name} produced {added}, expected {TOTAL_PER_DOMAIN}")

    if len(questions) != TOTAL_QUESTIONS:
        raise AssertionError(f"generated {len(questions)} questions, expected {TOTAL_QUESTIONS}")

    unique = set(questions)
    if len(unique) != len(questions):
        raise AssertionError("duplicate question bodies detected")

    return questions


def write_questions(questions: list[str]) -> None:
    QUESTIONS_DIR.mkdir(parents=True, exist_ok=True)
    for old in QUESTIONS_DIR.glob("question_*.md"):
        old.unlink()

    for idx, question in enumerate(questions, start=1):
        path = QUESTIONS_DIR / f"question_{idx:05d}.md"
        path.write_text(question, encoding="utf-8")


def main() -> None:
    questions = generate_questions()
    write_questions(questions)
    written = len(list(QUESTIONS_DIR.glob("question_*.md")))
    if written != TOTAL_QUESTIONS:
        raise AssertionError(f"wrote {written} files, expected {TOTAL_QUESTIONS}")
    print(f"Wrote {written} question files to {QUESTIONS_DIR}")


if __name__ == "__main__":
    main()

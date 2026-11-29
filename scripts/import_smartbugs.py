import argparse
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "230e649123477eff332742a59a1c7cc6dc286cab"

SELECTED = {
    "dataset/reentrancy/etherbank.sol": "etherbank.sol",
    "dataset/reentrancy/etherstore.sol": "etherstore.sol",
    "dataset/reentrancy/reentrance.sol": "donations.sol",
    "dataset/reentrancy/simple_dao.sol": "simple_dao.sol",
    "dataset/reentrancy/reentrancy_bonus.sol": "bonus_rewards.sol",
    "dataset/reentrancy/modifier_reentrancy.sol": "airdrop_token.sol",
    "dataset/reentrancy/0x23a91059fdc9579a9fbd0edc5f2ea0bfdb70deb4.sol": "private_bank.sol",
    "dataset/reentrancy/0x7541b76cb60f4c60af330c208b0623b7f54bf615.sol": "u_bank.sol",
    "dataset/arithmetic/integer_overflow_1.sol": "seller_account.sol",
    "dataset/arithmetic/integer_overflow_mul.sol": "multiplier.sol",
    "dataset/arithmetic/integer_overflow_minimal.sol": "countdown.sol",
    "dataset/arithmetic/integer_overflow_multitx_onefunc_feasible.sol": "two_step_counter.sol",
    "dataset/arithmetic/timelock.sol": "timelock.sol",
    "dataset/arithmetic/token.sol": "token.sol",
    "dataset/arithmetic/tokensalechallenge.sol": "token_sale.sol",
    "dataset/arithmetic/BECToken.sol": "bec_token.sol",
}

RENAMES = {
    "dataset/reentrancy/reentrance.sol": {"Reentrance": "Donations"},
    "dataset/reentrancy/reentrancy_bonus.sol": {"Reentrancy_bonus": "BonusRewards"},
    "dataset/reentrancy/modifier_reentrancy.sol": {"ModifierEntrancy": "AirdropToken"},
    "dataset/arithmetic/integer_overflow_1.sol": {"Overflow": "SellerAccount"},
    "dataset/arithmetic/integer_overflow_mul.sol": {"IntegerOverflowMul": "Multiplier"},
    "dataset/arithmetic/integer_overflow_minimal.sol": {"IntegerOverflowMinimal": "Countdown"},
    "dataset/arithmetic/integer_overflow_multitx_onefunc_feasible.sol": {
        "IntegerOverflowMultiTxOneFuncFeasible": "TwoStepCounter"
    },
    "dataset/arithmetic/tokensalechallenge.sol": {"TokenSaleChallenge": "TokenSale"},
}

CUTS = {"dataset/reentrancy/modifier_reentrancy.sol": "contract attack"}


def convert(relative: str, source: str) -> str:
    for old, new in RENAMES.get(relative, {}).items():
        source = re.sub(rf"\b{re.escape(old)}\b", new, source)
    marker = CUTS.get(relative)
    if marker:
        source = source[: source.index(marker)].rstrip() + "\n"
    return source


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy the selected SmartBugs-curated contracts into contracts/public/.")
    parser.add_argument("smartbugs", type=Path, help="checkout of smartbugs-curated")
    args = parser.parse_args()

    out_dir = ROOT / "contracts" / "public"
    out_dir.mkdir(parents=True, exist_ok=True)
    for relative, name in SELECTED.items():
        source = (args.smartbugs / relative).read_text(encoding="utf-8")
        (out_dir / name).write_text(convert(relative, source), encoding="utf-8", newline="\n")
        print(f"{relative} -> contracts/public/{name}")
    shutil.copyfile(args.smartbugs / "LICENSE", out_dir / "LICENSE-smartbugs-curated")


if __name__ == "__main__":
    main()

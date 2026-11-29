/*
 * Safe twin of SmartBugs-curated dataset/arithmetic/integer_overflow_mul.sol
 * (Apache-2.0, commit 230e649). Changed by the team: neutral contract name
 * and a check that the multiplication does not wrap.
 */

pragma solidity ^0.4.19;

contract Multiplier {
    uint public count = 2;

    function run(uint256 input) public {
        require(input == 0 || (count * input) / input == count);
        count *= input;
    }
}

pragma solidity ^0.8.20;

contract Tally {
    uint256 public total;

    function add(uint256 amount) external {
        unchecked {
            uint256 next = total + amount;
            require(next >= total);
            total = next;
        }
    }
}

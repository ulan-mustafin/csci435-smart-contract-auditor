pragma solidity ^0.8.20;

contract PointsLedger {
    mapping(address => uint256) public balances;

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function transfer(address to, uint256 amount) external {
        require(balances[msg.sender] >= amount);
        unchecked {
            balances[msg.sender] -= amount;
            balances[to] += amount;
        }
    }
}

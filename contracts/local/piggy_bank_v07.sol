pragma solidity ^0.7.6;

contract PiggyBank {
    mapping(address => uint256) public savings;

    function deposit() external payable {
        savings[msg.sender] += msg.value;
    }

    function withdraw(uint256 amount) external {
        savings[msg.sender] -= amount;
        msg.sender.transfer(amount);
    }
}

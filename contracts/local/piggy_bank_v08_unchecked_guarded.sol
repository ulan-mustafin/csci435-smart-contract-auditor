pragma solidity ^0.8.20;

contract PiggyBank {
    mapping(address => uint256) public savings;

    function deposit() external payable {
        savings[msg.sender] += msg.value;
    }

    function withdraw(uint256 amount) external {
        require(savings[msg.sender] >= amount);
        unchecked {
            savings[msg.sender] -= amount;
        }
        payable(msg.sender).transfer(amount);
    }
}

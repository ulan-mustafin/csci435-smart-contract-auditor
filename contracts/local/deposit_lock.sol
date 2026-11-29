pragma solidity ^0.8.20;

contract DepositLock {
    mapping(address => uint256) public balance;
    mapping(address => uint256) public unlockAt;

    function deposit() external payable {
        balance[msg.sender] += msg.value;
        unlockAt[msg.sender] = block.timestamp + 30 days;
    }

    function extendLock(uint256 extraSeconds) external {
        unchecked {
            unlockAt[msg.sender] += extraSeconds;
        }
    }

    function withdraw() external {
        require(block.timestamp >= unlockAt[msg.sender], "locked");
        uint256 amount = balance[msg.sender];
        balance[msg.sender] = 0;
        payable(msg.sender).transfer(amount);
    }
}

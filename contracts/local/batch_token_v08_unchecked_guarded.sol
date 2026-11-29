pragma solidity ^0.8.20;

contract BatchToken {
    mapping(address => uint256) public balanceOf;

    constructor(uint256 supply) {
        balanceOf[msg.sender] = supply;
    }

    function batchTransfer(address[] calldata receivers, uint256 value) external {
        uint256 count = receivers.length;
        uint256 amount;
        unchecked {
            amount = count * value;
        }
        require(count > 0 && count <= 20);
        require(amount / count == value);
        require(value > 0 && balanceOf[msg.sender] >= amount);

        balanceOf[msg.sender] -= amount;
        for (uint256 i = 0; i < count; i++) {
            balanceOf[receivers[i]] += value;
        }
    }
}
